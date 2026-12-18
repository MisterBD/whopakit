/* Whopakit v2 front end: vanilla JS + cytoscape.js. Routes: #/brand/<key> #/brands[?min=N] #/allergens #/recalls[?country=DE&link=brand_name] #/recall/<id>[?asof=YYYY-MM-DD&country=<name>] #/why/<recall>/<product> #/plants #/plant/<code> #/cascades #/cascade/<plant>/<start> #/search/<q> #/product/<barcode> #/scan (the scanner over the home page) (and legacy #plant/<code>). */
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
/* ---------- notices from every European authority: flag, authority, language of the text, how it reaches the graph ---------- */
/* flags (nav lot, 11/12): local SVG files (flag-icons, MIT) in static/brand/flags, never emoji (Windows shows two letters).
   A code or an English name ("FR", "UK", "EU", "France"); no file for it = no flag, the name alone */
const FLAG_SET = new Set('ad ae al am ar at au az ba be bg bl br by ca ch ci cl cn co cy cz de dk dz ec ee eg es eu fi fo fr gb ge gf gg gi gl gp gr hk hr hu id ie il im in is it je jo jp kr kw lb li lt lu lv ma mc md me mf mk mq mt mx my nc nl no nz pe pf ph pl pm pt qa re ro rs ru sa se sg si sk sm sn th tn tr tw ua us uy va vn wf xk yt za'.split(' '));
const ccOf = x => { try{ return String(I.countryCode ? I.countryCode(x) : (/^[A-Za-z]{2}$/.test(String(x || '').trim()) ? String(x).trim() : '')).toLowerCase(); }catch(e){ return ''; } };
const flagUrl = x => { let c = ccOf(x); if(c === 'uk') c = 'gb'; if(c === 'el') c = 'gr'; return FLAG_SET.has(c) ? `/static/brand/flags/${c}.svg` : ''; };
const flag = cc => { const u = flagUrl(cc); return u ? `<img class="cflag" src="${u}" alt="" width="20" height="15" decoding="async" title="${esc(country(cc))}">` : ''; };
/* a country as a label: a square tag with its flag, so that it never reads as a brand, a retailer or a plant */
const ctag = (cc, extra) => { const n = country(cc); return n ? `<span class="ctag">${flag(cc)}<span>${esc(n)}</span>${extra || ''}</span>` : ''; };
const langName = l => { try{ return new Intl.DisplayNames([I.locale()], {type: 'language'}).of(l) || l; }catch(e){ return l; } };
const noticeLang = r => String((r && r.lang) || (!r || !r.country || r.country === 'FR' ? 'fr' : '')).slice(0, 2).toLowerCase();
const noticeSrc = r => !r || !r.authority || /rappelconso/i.test(r.authority) ? 'RappelConso' : String(r.authority);
/* the language badge of a notice text: its language, the authority on hover */
const srcOf = r => { const l = noticeLang(r); return !l || l === I.lang() ? '' : `<span class="sp-src" title="${T('lang.src_orig', {lang: langName(l), source: noticeSrc(r)})}">${esc(l.toUpperCase())}</span>`; };
/* a notice title: the English translation when there is one (the badge shows and, tapped, swaps in the original),
   otherwise the title as published with its language badge. badge:false leaves the badge to a list header */
function ntitle(r, o){
  o = o || {};
  const l = noticeLang(r), orig = cap(r.title || ''), tr = cap(r.title_en || ''), en = tr && tr.toLowerCase() !== orig.toLowerCase() ? tr : '';
  if(en && l && l !== I.lang()) return `<span class="ntitle" lang="en" data-tr>${esc(en)}</span><button type="button" class="sp-src tr" data-orig="${esc(orig)}" data-en="${esc(en)}" data-l="${esc(l)}" aria-pressed="false" title="${T('lang.tr_title', {lang: langName(l), text: orig})}">${esc(l.toUpperCase())}</button>`;
  return `<span class="ntitle" lang="${esc(l || 'und')}">${esc(orig || (o.fallback || ''))}</span>${o.badge === false ? '' : srcOf(r)}`;
}
/* one badge for a whole list when every notice is in the same language, none per item; mixed lists badge each item */
const listLangs = rs => { const ls = new Set(rs.map(noticeLang)); return ls.size === 1 ? [...ls][0] : null; };
const listSrc = rs => { const l = listLangs(rs); return l ? srcOf({lang: l, authority: rs[0] && rs[0].authority}) : ''; };
/* how a notice reaches the graph (r.link): barcode, health mark, brand name only, from the pack photo, likely product */
function linkBadges(link){
  const s = String(link || ''), out = [];
  if(/barcode/.test(s)) out.push(['bc', 'link.barcode']);
  if(/health_mark/.test(s)) out.push(['hm', 'link.health_mark']);
  if(s === 'brand_name') out.push(['bn', 'link.brand_name']);
  if(s === 'likely_product') out.push(['lp', 'link.likely_product']);
  if(/photo/.test(s)) out.push(['ph', 'link.photo']);
  return out.map(([c, k]) => `<span class="lk lk-${c}" title="${T(k + '_t')}">${T(k)}</span>`).join('');
}
const graphLink = r => !/^(brand_name|likely_product)$/.test(String((r && r.link) || ''));
/* "🇩🇪 BVL / Lebensmittelwarnung.de · 4 Dec 2026" */
const noticeLine = r => `<span class="nline">${flag(r.country || 'FR')}<span class="nsrc">${esc(noticeSrc(r))}</span>${r.date ? `<span class="nsep" aria-hidden="true">·</span><span class="ndate">${fdate(r.date)}</span>` : ''}</span>`;
/* names shown in the active language; CC_BY_NAME remembers the code behind each name (graph nodes are keyed by name) */
const CC_BY_NAME = {};
const country = cc => { const n = I.country(cc); if(n && cc && !CC_BY_NAME[n]) CC_BY_NAME[n] = cc; return n; };
const store = { get(k){ try{ return localStorage.getItem(k); }catch(e){ return null; } }, set(k,v){ try{ localStorage.setItem(k,v); }catch(e){} } };

/* ---------- brand family types (same reference lists as the Galaxy view) ---------- */
const norm = s => String(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9+]+/g,' ').trim();
const RETAIL = ['albert heijn','aldi','asda','auchan','billa','biocoop','carrefour','casino','conad','continente','coop','cora','delhaize','dia','edeka','eroski','esselunga','eurospin','hofer','intermarche','jumbo','kaufland','e leclerc','leclerc','lidl','marks spencer','marks and spencer','mercadona','migros','monoprix','morrisons','netto','penny','picard','pingo doce','rewe','sainsbury s','sainsburys','by sainsbury s','spar','systeme u','u','tesco','waitrose','franprix','leader price','petit prix','paturages','reflets de france','nos regions ont du talent','marque repere','eco+','chene d argent','milbona','milsani','pilos','deluxe','k classic','ja','gut gunstig','hacendado','colruyt','boni','everyday','top budget','bien vu','u bio','carrefour bio','carrefour classic','casino delices','monoprix gourmet','auchan gourmet','match','simply','g20','super u','hyper u','lidl deluxe','envia','cien','solevita','dulano','pikok','chef select','tous les jours','a l oeil','grand jury','croc frais','la belle henriette','monique ranou','tradilege','fine france','prix mini','produits blancs','la vie claire','marche franprix','franprix','groupe casino','groupe carrefour','groupe auchan','cooperative u','francap','tlj','interdis'];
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
/* every brand name opens its page, #/brand/<key>: the key is the slug of the name, made like build.slug on the server
   (the API also resolves brand keys, aliases and names). A span with data-brand, so that it also works inside a link card */
const slugKey = s => String(s ?? '').normalize('NFKD').replace(/[^\x00-\x7f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
const brandKey = name => { const n = String(name ?? '').trim(); return !n || NOBRAND.test(n) || n === t('brand.none') ? '' : slugKey(n); };
const brandHref = key => '#/brand/' + encodeURIComponent(key);
const chip = (name, extra) => { const u = extra === 'red' ? null : logoUrl(name), k = extra === 'red' || /\bnl\b/.test(extra || '') ? '' : brandKey(name);
  return `<span class="chip ${extra || famType(name)}${u ? ' has-logo' : ''}${k ? ' blink' : ''}"${k ? ` data-brand="${esc(k)}" role="link" tabindex="0" title="${T('bp.open', {name})}"` : ''}>${u ? `<img class="clogo" src="${esc(u)}" alt="" loading="lazy" onerror="this.parentNode.classList.remove('has-logo');this.remove()">` : ''}${esc(name)}</span>`; };

/* logo bubble in a list row (plant page, brand families made here): the brand logo, or its initial */
const NOBRAND = /^(sans marque|no brand|ohne marke|sin marca|senza marchio|unbranded|geen merk|bez marki|sem marca)$/i;
const flogo = name => { if(NOBRAND.test(String(name || '').trim())) return '<span class="flogo ini none" aria-hidden="true"></span>';
  const u = logoUrl(name); const ini = esc((String(name || '?').trim()[0] || '?').toUpperCase());
  return u ? `<img class="flogo" src="${esc(u)}" alt="" loading="lazy" onerror="this.outerHTML='<span class=&quot;flogo ini&quot;>${ini}</span>'">` : `<span class="flogo ini" aria-hidden="true">${ini}</span>`; };

/* wide wordmarks (nav lot, 11/12): a logo much wider than tall reads as tiny text in a round bubble ("mamie nova", "Auchan").
   Once loaded it gets the class "wide" and a plate of its own shape (sp.css); the brand name stays written next to it.
   The graph does the same for its logo nodes (buildGraph) */
const WIDE = 2.1;
document.addEventListener('load', e => {
  const im = e.target;
  if(!im || im.tagName !== 'IMG' || !im.matches('.clogo, .flogo, .bbub img')) return;
  if(im.naturalWidth && im.naturalHeight && im.naturalWidth / im.naturalHeight >= WIDE){ im.classList.add('wide'); if(im.parentElement && im.parentElement.classList.contains('bbub')) im.parentElement.classList.add('wide'); }
}, true);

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

/* ---------- plant names first: "Novandie, Vieil-Moutier" big, the code small. Names and towns come from the official lists
   of approved plants (API: name/town on plant rows, plant_name/plant_town on rows that point at a plant, and data.plant_names
   for codes listed as plain strings). No name in the lists: the code big, the town small ---------- */
const PMETA = {};
const notePlants = j => { try{ const m = j && j.data && j.data.plant_names; if(m && typeof m === 'object') Object.assign(PMETA, m); }catch(e){ /* no names */ } return j; };
const LOWERW = new Set(['de','du','des','la','le','les','et','au','aux','en','sur','sous','d','l','di','da','del','della','dei','y','van','der','den','het','und','von','zu','dos','das','do','of','and','the']);
const UPW = new Set(['SARL','SCEA','EARL','GAEC','EURL','SASU','SCOP','SICA','SAEM','GMBH','SPRL','BVBA']);
/* official lists are often in capitals: "SA PERRIN VERMOT" -> "SA Perrin Vermot"; words already in mixed case stay as they are */
const niceName = s => String(s ?? '').trim().replace(/\s+/g, ' ').replace(/[A-Za-zÀ-ÖØ-öø-ÿ]+/g, (w, off) => {
  if(w !== w.toUpperCase()) return w;
  const lw = w.toLowerCase();
  if(LOWERW.has(lw)) return off > 0 ? lw : w[0] + lw.slice(1);
  if(w.length <= 3 || UPW.has(w)) return w;
  return w[0] + lw.slice(1);
});
const codeTxt = code => { const o = ovalParts(code); return o.n && o.n !== code ? `${o.cc} ${o.n}` : String(code ?? ''); };
const plantOf = (code, name, town) => { const m = PMETA[code] || {};
  return {code: String(code ?? ''), name: niceName(name != null && name !== '' ? name : m.name), town: String((town != null && town !== '' ? town : m.town) ?? '').trim()}; };
/* one line of text: the name, or the code (short mentions, titles) */
const plantShort = (code, name) => plantOf(code, name).name || codeTxt(code);
/* graph node label: the name, then the code on its own line */
const plantLabel = (code, name) => { const p = plantOf(code, name); return p.name ? `${p.name}\n${codeTxt(code)}` : codeTxt(code); };
/* the name block: name and town big, a small oval with the code under it. o: {href, cls ('sm' | 'lg' | 'xl'), nocode} */
function plantName(code, name, town, o){
  o = o || {};
  const p = plantOf(code, name, town), tag = o.href ? 'a' : 'span';
  const big = `<span class="pn-n${p.name ? '' : ' pn-code'}">${esc(p.name || codeTxt(code))}</span>${p.town ? `<span class="pn-t">, ${esc(p.town)}</span>` : ''}`;
  return `<${tag} class="pname${o.cls ? ' ' + o.cls : ''}"${o.href ? ` href="${o.href}"` : ''}><span class="pn-l">${big}</span>${p.name && !o.nocode ? oval(code, 'mini') : ''}</${tag}>`;
}

/* ---------- plant (factory) icon, from assets/icon-plant.svg, inlined so it can take any colour ---------- */
const PLANT_PATHS = '<path d="M2 21h20"/><path d="M3 21V11l5 3.2V11l5 3.2V11l5 3.2V4.5a.5.5 0 0 1 .5-.5h2a.5.5 0 0 1 .5.5V21"/><path d="M7 17.5h1.5M11 17.5h1.5M15 17.5h1.5"/>';
const RECALL_PATHS = '<path d="M10.3 3.9L2.4 17.6a2 2 0 0 0 1.7 3h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4.5"/><path d="M12 17h.01"/>';
const svgIcon = (paths, sw) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${sw||1.75}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
const picon = cls => `<span class="picon b1p ${cls||''}" title="${T('plant.word')}"><svg aria-hidden="true" viewBox="0 0 48 48"><use href="/static/brand/icons.svg?v=1#b1-usine"/></svg></span>`;
const dataSvg = (paths, color, sw) => 'data:image/svg+xml;utf8,' + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round">${paths}</svg>`);
const PLANT_IMG = dataSvg(PLANT_PATHS, '#2F4A35', 1.9);
const RECALL_IMG = dataSvg(RECALL_PATHS, '#FFFFFF', 2);

/* ---------- images with an elegant fallback ---------- */
const PH = '<div class="ph"><svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M14 15h20l2 6v19a3 3 0 0 1-3 3H15a3 3 0 0 1-3-3V21z"/><path d="M12 21h24"/><path d="M17 9h14v6H17z"/><ellipse cx="24" cy="31" rx="6.5" ry="4"/></svg></div>';
window.spFail = el => { const n = el.nextElementSibling; if(n && n.classList.contains('imcr')) n.remove(); el.outerHTML = PH; };
/* Notice photos are shown from the authority's own server (hotlinked, never copied, stored or edited here). Photos whose
   terms forbid changes (gov.pl images CC BY-NC-ND 4.0, lebensmittelwarnung.de "unchanged") are shown whole, never
   cropped, and never drawn into the round nodes of the graph. Photos with no re-use at all (ages.at all rights reserved,
   public.lu no reproduction) are not shown: the official notice is linked instead. */
const IMG_ND = /^https?:\/\/(?:www\.gov\.pl|www\.lebensmittelwarnung\.de)\//i;
const IMG_HIDE = /^https?:\/\/(?:www\.ages\.at|securite-alimentaire\.public\.lu)\//i;
const IMG_LIC = {'gov.pl': 'CC BY-NC-ND 4.0'};
const imgNd = src => IMG_ND.test(src || '');
const imgHide = src => IMG_HIDE.test(src || '');
const imgShown = src => src && !imgHide(src) ? src : '';
const imgHost = src => { try { return new URL(src).hostname.replace(/^www\./, ''); } catch(e) { return ''; } };
const pimg = src => src && !imgHide(src) ? `<img src="${esc(src)}"${imgNd(src) ? ' class="nd"' : ''} loading="lazy" alt="" onerror="spFail(this)">` : PH;
/* the source written on a European notice photo (RappelConso photos are credited in the footer, product photos too);
   for a photo that is not shown, a pointer to the official notice (a link when the frame is not itself a link) */
const imgCredit = (src, who, url) => {
  if(imgHide(src)) return `<span class="imcr imoff">${url ? `<a href="${esc(url)}" target="_blank" rel="noopener">${T('img.on_notice')} ↗</a>` : T('img.on_notice')}</span>`;
  const h = src ? imgHost(src) : '';
  if(!h || /(^|\.)rappel\.conso\.gouv\.fr$|openfoodfacts\./.test(h)) return '';
  const lic = IMG_LIC[h];
  return `<span class="imcr">${T('img.credit', {src: who && !/rappelconso/i.test(who) ? who.replace(/\s*\([^)]*\)\s*$/, '') : h})}${lic ? ` · ${esc(lic)}` : ''}</span>`;
};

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
/* ---------- recall cascade backtest (/api/recalls/cascade-backtest): what happened next at the same plant ---------- */
let cascP = null;
/* an older API (no recall_countries_n in /api/stats) has no backtest route: never ask it, no 404 in the console */
const cascade = () => cascP || (cascP = statsAll().catch(() => null).then(sa => !sa || sa.recall_countries_n == null ? null
  : api('/api/recalls/cascade-backtest').then(j => j && j.data && j.data.headline ? j : null)).catch(() => { cascP = null; return null; }));
const CASC_C = {plant: '#C9654C', base: '#4C7FB8'};   /* after a first recall / similar quiet plants (validated pair) */
const pct0 = x => I.num(Number(x) || 0, {style: 'percent', maximumFractionDigits: Number(x) < 0.095 ? 1 : 0});
const num1 = x => I.num(Number(x) || 0, {maximumFractionDigits: 1});
/* round words for sentences: "about 3 in 10", "fewer than 1 in 25", "about 4 times" */
function cascWords(d){
  const h = d.headline, w = algList(d.windows).find(x => x.window_days === h.window_days) || {};
  const cons = (w.size_matched_with_older_recall || {});
  const nice = [10, 20, 25, 30, 40, 50, 100, 200];
  const b = nice.filter(n => Number(h.base) < 1 / n).pop() || 10;
  return {a: Math.max(1, Math.round(10 * Number(h.rate))), b, w: h.window_days, k: Math.max(1, Math.round(Number(cons.lift) || 0)), cons};
}
/* the 3 windows: after a first recall vs similar quiet plants, 95% interval whiskers (SVG, one axis, hover titles) */
function cascWindowsChart(d){
  const ws = algList(d.windows).filter(w => w.size_matched);
  const small = innerWidth < 600, W = small ? 340 : 560, H = small ? 230 : 250, L = 40, R = 8, Tp = 18, B = 40, ph = H - Tp - B;   /* a narrower drawing on phones keeps the text readable */
  const max = Math.max(0.05, ...ws.map(w => Math.max(w.size_matched.rate_ci[1], w.size_matched.base_ci[1]))) * 1.12;
  const y = v => Tp + ph - ph * v / max, gw = (W - L - R) / ws.length, bw = Math.min(24, gw / 4);
  const ticks = [0, 0.1, 0.2, 0.3, 0.4, 0.5].filter(v => v <= max);
  const bar = (x, v, ci, c, tip) => `<g><title>${esc(tip)}</title><path data-grow="y" d="M${x} ${y(0)}V${y(v) + 4}q0 -4 4 -4h${bw - 8}q4 0 4 4V${y(0)}z" fill="${c}"/>
    <path d="M${x + bw / 2} ${y(ci[1])}V${y(ci[0])}M${x + bw / 2 - 5} ${y(ci[1])}h10M${x + bw / 2 - 5} ${y(ci[0])}h10" stroke="#2F3A2F" stroke-width="1.5" fill="none"/>
    <text x="${x + bw / 2}" y="${y(ci[1]) - 6}" text-anchor="middle" class="cv" data-countin>${esc(pct0(v))}</text></g>`;
  return `<svg class="cchart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${T('casc.ch1_aria')}">
    ${ticks.map(v => `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" class="grid"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end" class="ax">${esc(pct0(v))}</text>`).join('')}
    ${ws.map((w, i) => { const x0 = L + i * gw + gw / 2 - bw - 1, m = w.size_matched;
      return bar(x0, m.rate, m.rate_ci, CASC_C.plant, t('casc.tip_plant', {d: w.window_days, v: pct0(m.rate), lo: pct0(m.rate_ci[0]), hi: pct0(m.rate_ci[1]), k: m.cascades, n: m.events}))
        + bar(x0 + bw + 2, m.base, m.base_ci, CASC_C.base, t('casc.tip_base', {d: w.window_days, v: pct0(m.base), lo: pct0(m.base_ci[0]), hi: pct0(m.base_ci[1])}))
        + `<text x="${L + i * gw + gw / 2}" y="${H - 14}" text-anchor="middle" class="axl">${esc(t('casc.days', {n: w.window_days}))}</text>`; }).join('')}
    <line x1="${L}" x2="${W - R}" y1="${y(0)}" y2="${y(0)}" class="base"/></svg>
    <div class="cleg"><span><i style="background:${CASC_C.plant}"></i>${T('casc.leg_plant')}</span><span><i style="background:${CASC_C.base}"></i>${T('casc.leg_base')}</span><span class="wh">${T('casc.leg_ci')}</span></div>`;
}
/* a right-aligned SVG label on one or two lines, centred on y */
function svgLines(txt, max, x, y, cls){
  const words = String(txt).split(' '), lines = [''];
  words.forEach(w => { const cur = lines[lines.length - 1]; if(cur && (cur + ' ' + w).length > max && lines.length < 2) lines.push(w); else lines[lines.length - 1] = cur ? cur + ' ' + w : w; });
  return `<text x="${x}" y="${y + 4 - (lines.length - 1) * 6.5}" text-anchor="end" class="${cls}">${lines.map((l, i) => `<tspan x="${x}" dy="${i ? 13 : 0}">${esc(l)}</tspan>`).join('')}</text>`;
}
/* lift by hazard: one dot per hazard with its 95% interval, the line at 1 = as often as similar plants */
function cascHazardChart(d){
  const hz = algList(d.by_hazard).filter(x => x.k && x.events >= 30 && x.lift_ci).sort((a, b) => b.lift - a.lift);
  if(!hz.length) return '';
  const small = innerWidth < 600, W = small ? 340 : 560, rowH = 30, Tp = 10, B = 34, L = small ? 118 : 150, R = small ? 44 : 54, H = Tp + rowH * hz.length + B;
  const max = Math.ceil(Math.max(...hz.map(x => x.lift_ci[1])) / 5) * 5, x = v => L + (W - L - R) * v / max;
  const ticks = []; for(let v = 0; v <= max; v += (small && max > 15 ? 10 : 5)) ticks.push(v);
  return `<svg class="cchart hz" viewBox="0 0 ${W} ${H}" role="img" aria-label="${T('casc.ch2_aria')}">
    ${ticks.map(v => `<line x1="${x(v)}" x2="${x(v)}" y1="${Tp}" y2="${H - B}" class="grid"/><text x="${x(v)}" y="${H - B + 16}" text-anchor="middle" class="ax">${v ? '×' + v : '0'}</text>`).join('')}
    <line x1="${x(1)}" x2="${x(1)}" y1="${Tp - 4}" y2="${H - B}" class="one"/>
    ${hz.map((h, i) => { const cy = Tp + rowH * i + rowH / 2;
      return `<g><title>${esc(t('casc.tip_hz', {hz: t('hz.' + h.k), v: num1(h.lift), lo: num1(h.lift_ci[0]), hi: num1(h.lift_ci[1]), k: h.cascades, n: h.events}))}</title>
        ${svgLines(t('hz.' + h.k), small ? 15 : 22, L - 10, cy, 'hzl')}
        <line x1="${x(h.lift_ci[0])}" x2="${x(h.lift_ci[1])}" y1="${cy}" y2="${cy}" stroke="#2F3A2F" stroke-width="2" stroke-linecap="round"/>
        <circle cx="${x(h.lift)}" cy="${cy}" r="5" fill="${CASC_C.plant}" stroke="#fff" stroke-width="2"/>
        <text x="${W - R + 8}" y="${cy + 4}" class="cv" data-countin>×${esc(num1(h.lift))}</text></g>`; }).join('')}</svg>
    <div class="cleg"><span><i class="dash"></i>${T('casc.one')}</span><span class="wh">${T('casc.leg_ci')}</span></div>`;
}
function cascSection(j){
  const d = j.data, h = d.headline, cw = cascWords(d), ob = d.other_brand || {};
  const cons = cw.cons, ex = algList(d.examples).filter(e => e.plant).slice(0, 3);
  const exRow = e => `<a class="list-item" href="#/plant/${encodeURIComponent(e.plant)}"><div class="d">${fdate(e.first_date)} · ${esc(plantShort(e.plant))}</div>
    <div class="t">${T('casc.ex', {n: Number(e.later_total) || 0, d: h.window_days})}${e.other_brand ? ` · ${T('casc.ex_other')}` : ''}</div></a>`;
  return `<section class="pv-sec casc" id="casc">${pvHead(T('casc.eyebrow'), T('casc.h'), T('casc.sub'), true)}
    <div class="card casc-card">
      <p class="casc-lead" data-countin>${T('casc.lead', {a: cw.a, w: cw.w, b: cw.b})}</p>
      <p class="casc-cons">${T('casc.cons', {k: cw.k})}</p>
      <div class="casc-charts">
        <figure><figcaption>${T('casc.ch1_h')}</figcaption>${cascWindowsChart(d)}</figure>
        <figure><figcaption>${T('casc.ch2_h')}</figcaption>${cascHazardChart(d)}</figure>
      </div>
      <p class="fnote">${T('casc.other_brand', {p: pct0(ob.share_with_other_brand || 0)})}</p>
      <details class="casc-m"><summary>${T('casc.method_h')}</summary>
        <p>${T('casc.exact', {n: h.events, k: h.cascades, w: h.window_days, r: pct0(h.rate), b: pct0(h.base), l: num1(h.lift), lo: num1(h.lift_ci[0]), hi: num1(h.lift_ci[1]), cl: num1(cons.lift), clo: num1((cons.lift_ci || [])[0]), chi: num1((cons.lift_ci || [])[1])})}</p>
        <p lang="en">${esc(d.method || '')}</p>
        <table class="casc-t"><thead><tr><th>${T('casc.th_w')}</th><th>${T('casc.th_n')}</th><th>${T('casc.leg_plant')}</th><th>${T('casc.leg_base')}</th><th>${T('casc.th_lift')}</th></tr></thead>
          <tbody>${algList(d.windows).filter(w => w.size_matched).map(w => { const m = w.size_matched; return `<tr><td>${esc(t('casc.days', {n: w.window_days}))}</td><td>${fmt(m.events)}</td><td>${esc(pct0(m.rate))} <small>[${esc(pct0(m.rate_ci[0]))}, ${esc(pct0(m.rate_ci[1]))}]</small></td><td>${esc(pct0(m.base))}</td><td>×${esc(num1(m.lift))} <small>[${esc(num1(m.lift_ci[0]))}, ${esc(num1(m.lift_ci[1]))}]</small></td></tr>`; }).join('')}</tbody></table>
      </details>
      ${ex.length ? `<div class="casc-ex"><div class="h3">${T('casc.ex_h')}</div>${ex.map(exRow).join('')}</div>` : ''}
    </div>${terminal(j.queries)}</section>`;
}
/* on a recall page: the general finding, and what happened at THIS plant in the 90 days after this notice */
function nextCard(cj, d){
  const r = d.recall, w = 90, rd = String(r.date || '').slice(0, 10);
  const later = algList(d.other_notices).filter(o => { const x = dayDiff(rd, String(o.date || '').slice(0, 10)); return x > 0 && x <= w; });
  const last = cj && cj.data && cj.data.data ? String(cj.data.data.last_date || '') : '';
  const open = last && dayDiff(rd, last) < w;
  const here = later.length ? T('casc.here_n', {n: later.length, d: w}) : open ? T('casc.here_open', {d: w}) : T('casc.here_none', {d: w});
  const cw = cj ? cascWords(cj.data) : null;
  /* one ratio only, the most prudent one (against plants of the same size and country that had recalls before too) */
  return `<section class="card nextc">
    <div class="eyebrow"><i class="rec"></i>${T('casc.next_eyebrow')}</div>
    <p class="nx-here">${picon('xs')}<span>${here}</span></p>
    ${cw ? `<p class="nx-gen">${TR('casc.next_one', {w: cw.w, k: cw.k})}</p>
      <a class="lnkbtn" href="#/allergens?casc">${T('casc.open')} →</a>` : ''}
  </section>`;
}
function btSection(j, page){
  const d = j.data, tested = Number(d.tested), hits = Number(d.hits) || 0;
  const share = hits / tested, base = d.baseline != null ? Number(d.baseline) : null;   /* from the counts, so the bar says 79% like 58 of 73 */
  const size = d.baseline_same_size != null && isFinite(Number(d.baseline_same_size)) ? Number(d.baseline_same_size) : null;   /* plants with as many products: the honest baseline */
  const pct = x => I.num(x, {style: 'percent', maximumFractionDigits: 0});
  const bar = (cls, label, v) => `<div class="bt-bar ${cls}"><span class="l">${label}</span><span class="tr"><i data-grow="w" style="width:${Math.max(1, Math.min(100, 100 * v)).toFixed(1)}%"></i></span><b data-countin>${esc(pct(v))}</b></div>`;
  const ex = algList(d.examples).filter(e => e.id).slice(0, 3);
  return `<div class="shead"><div><div class="eyebrow"><i data-eb="bt.eyebrow"></i>${T('bt.eyebrow')}</div><h2>${T('bt.title')}</h2><p>${T('bt.intro')}</p></div></div>
    <section class="card btcard">
      <div class="bt-main">
        <p class="bt-lead" data-countin>${size != null ? T('bt.lead_size_html', {k: hits, n: tested, share: pct(share), size: pct(size)}) : T('bt.lead_html', {k: hits, n: tested, base: base != null ? pct(base) : '?'})}</p>
        <div class="bt-bars">${bar('same', T('bt.same'), share)}${size != null ? bar('size', T('bt.same_size'), size) : ''}${base != null ? bar('rnd', T('bt.random'), base) : ''}</div>
        <p class="fnote">${T('bt.caveat')}</p>
      </div>
      ${ex.length ? `<div class="bt-ex"><div class="h3">${T('bt.examples_h')}${srcFr()}</div>${ex.map(e => `<a class="list-item" href="#/recall/${encodeURIComponent(e.id)}">
        <div class="d">${fdate(e.date)}${e.plant ? ` · ${esc(plantShort(e.plant, e.plant_name))}` : ''}</div>
        ${algList(e.allergens).length ? `<div class="chips">${algList(e.allergens).map(a => algChip(a, 'u')).join('')}</div>` : ''}
        ${e.reason ? `<div class="r" lang="fr">${esc(cap(e.reason))}${String(e.reason).length >= 160 ? '…' : ''}</div>` : ''}</a>`).join('')}</div>` : ''}
    </section>${page ? '' : `<div class="more"><a class="btn sm" href="#/allergens">${T('bt.open_page')} →</a></div>`}${terminal(j.queries)}`;
}

/* home: connect your own AI to the graph: the food tools over MCP (public, read-only, on our API server) and Relate's
   own MCP server run locally on a file loaded from its URL (not served by the VM). Empty URL = no section. */
const MCP_URL = (window.SAME_PLANT_MCP_URL !== undefined) ? window.SAME_PLANT_MCP_URL : 'https://mcp.whopakit.org/tools/mcp';
function mcpSection(){
  if(!MCP_URL) return '';
  const u = esc(MCP_URL);
  const snip = (label, code) => `<div class="mcp-snip"><div class="mcp-l">${label}</div><pre><code>${code}</code></pre></div>`;
  return `<div class="shead"><div><div class="eyebrow"><i data-eb="mcp.eyebrow"></i>${T('mcp.eyebrow')}</div><h2>${T('mcp.title')}</h2><p>${T('mcp.intro')}</p></div></div>
    <section class="card mcpcard">
      <div class="mcp-main">
        <div class="mcp-l">${T('mcp.url_label')}</div>
        <div class="mcp-url"><code id="mcpurl">${u}</code><button class="btn" type="button" id="mcpcopy">${T('mcp.copy')}</button></div>
        <ul class="mcp-rules"><li>${T('mcp.rule_tools_html')}</li><li>${T('mcp.rule_limits')}</li><li>${T('mcp.rule_until')}</li></ul>
        <p class="mcp-try"><b>${T('mcp.try')}</b> <span>${T('mcp.q1')}</span></p>
      </div>
      <div class="mcp-side">
        ${snip(T('mcp.claude_code'), `claude mcp add --transport http whopakit ${u}`)}
        ${snip(T('mcp.claude_app'), esc(t('mcp.claude_app_steps')))}
        ${snip(T('mcp.other'), esc(JSON.stringify({mcpServers: {'whopakit': {url: MCP_URL}}}, null, 2)))}
        ${snip(T('mcp.local'), 'claude mcp add whopakit-graph -- relate serve --database :memory: --load https://whopakit.org/static/data/morbier.rl --read-only --mcp stdio')}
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
  return notePlants(await r.json());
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

/* figures that count up when they come into view (nav lot, 11/12). [data-countin]: the first number of the element's text
   runs from 0 to its value (same decimals, same locale) and the original text is put back at the end, so the final figure
   is exactly the one written. [data-grow="w"]: a bar widens from 0; [data-grow="y"]: an SVG bar rises from its base.
   prefers-reduced-motion, or no IntersectionObserver: nothing moves, the figures are simply there. */
function countIn(root){
  if(REDUCED || !root || !('IntersectionObserver' in window)) return;
  const els = [...root.querySelectorAll('[data-countin]:not([data-cin]), [data-grow]:not([data-cin])')];
  if(!els.length) return;
  const loc = I.locale(), dec = (1.5).toLocaleString(loc).replace(/\d/g, '') || '.', grp = (12345).toLocaleString(loc).replace(/\d/g, '');
  const rx = (c) => c.replace(/[\\\]\-^]/g, '\\$&');
  const NUM = new RegExp('\\d(?:[\\d' + rx(grp) + rx(dec) + ']*\\d)?');
  const DUR = 1100, ease = k => 1 - Math.pow(1 - k, 4);
  const jobs = new Map();
  els.forEach(el => {
    el.setAttribute('data-cin', '1');
    if(el.hasAttribute('data-grow')){
      if(el.getAttribute('data-grow') === 'y') el.classList.add('cg0');
      else { const w = el.style.width; if(!w) return; el.style.width = '0'; jobs.set(el, () => { el.style.transition = 'width ' + DUR + 'ms cubic-bezier(.2,.7,.2,1)'; el.style.width = w; }); return; }
      jobs.set(el, () => el.classList.remove('cg0')); return;
    }
    const tw = document.createTreeWalker(el, NodeFilter.SHOW_TEXT); let node = null, n;
    while((n = tw.nextNode())) if(NUM.test(n.data)){ node = n; break; }
    if(!node) return;
    const orig = node.data, m = orig.match(NUM), tok = m[0];
    const parts = tok.split(dec), decs = parts.length > 1 ? parts[parts.length - 1].length : 0;
    const to = parseFloat(tok.split(grp).join('').split(dec).join('.'));
    if(!isFinite(to) || to <= 0) return;
    const pre = orig.slice(0, m.index), post = orig.slice(m.index + tok.length);
    const show = v => { node.data = pre + I.num(v, {minimumFractionDigits: decs, maximumFractionDigits: decs}) + post; };
    show(0);
    jobs.set(el, () => { const t0 = performance.now();
      const step = t => { const k = Math.min(1, (t - t0) / DUR); if(k < 1){ show(decs ? to * ease(k) : Math.round(to * ease(k))); requestAnimationFrame(step); } else node.data = orig; };
      requestAnimationFrame(step); });
  });
  const io = new IntersectionObserver((ents, obs) => ents.forEach(en => { if(!en.isIntersecting) return; obs.unobserve(en.target); const f = jobs.get(en.target); if(f) f(); }), {threshold: 0.3});
  jobs.forEach((f, el) => io.observe(el));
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
const MODES = [['brands','net.brands','<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 12V4h8l10 10-8 8z"/><circle cx="7.5" cy="8.5" r="1.5"/></svg>'],
  ['photos','net.photos','<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5-9 9"/></svg>'],
  ['nodes','net.nodes','<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><circle cx="5" cy="6" r="2"/><circle cx="19" cy="6" r="2"/><circle cx="6" cy="19" r="2"/><circle cx="18" cy="18" r="2"/><path d="m7 7 3 3m4 0 3-3m-3 7 3 3m-7-3-3 3"/></svg>']];
let netMode = store.get('sp-netmode2'); if(!MODES.some(m => m[0] === netMode)) netMode = 'brands';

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
  get country(){ return `<span><i class="dot lflag" aria-hidden="true"></i>${T('leg.country')}</span>`; },
  get recall(){ return `<span><i class="dot" style="background:var(--red);border-radius:3px"></i>${T('leg.recall')}</span>`; },
  get red(){ return `<span><i class="dot" style="background:var(--red);box-shadow:0 0 0 3px var(--red-a)"></i>${T('leg.red')}</span>`; },
  get before(){ return `<span><i class="dot" style="background:var(--red);box-shadow:0 0 0 3px var(--red-a)"></i>${T('leg.before')}</span>`; },
  get later(){ return `<span><i class="dot" style="background:var(--sp-recall-soft);border:2px dashed var(--sp-recall)"></i>${T('leg.later')}</span>`; },
  get check(){ return `<span><i class="dot" style="background:var(--sp-slate-soft);border:2px solid var(--sp-slate)"></i>${T('leg.check')}</span>`; },
  get sofar(){ return `<span><i class="dot" style="background:var(--red);box-shadow:0 0 0 3px var(--red-a)"></i>${T('leg.sofar')}</span>`; }
};

const CY_STYLE = [
  {selector:'node', style:{'label':'data(label)','font-family':'Nunito Sans, sans-serif','font-size':13,'font-weight':700,'color':'#2F3A2F','text-valign':'bottom','text-margin-y':6,'text-wrap':'ellipsis','text-max-width':118,'text-outline-color':'#FFFFFF','text-outline-width':3,'min-zoomed-font-size':5,'transition-property':'background-color, border-color, border-width','transition-duration':'0.35s'}},
  {selector:'node[kind="plant"]', style:{'background-color':'#8FB08F','background-image':PLANT_IMG,'background-width':'58%','background-height':'58%','background-image-crossorigin':'null','width':84,'height':84,'border-width':9,'border-color':'#8FB08F','border-opacity':.22,'color':'#3F5E45','font-family':'Nunito Sans, sans-serif','font-size':13,'font-weight':800,'text-margin-y':9,'text-wrap':'wrap','text-max-width':150,'line-height':1.2,'z-index':30,'underlay-color':'#8FB08F','underlay-padding':20,'underlay-opacity':.08,'underlay-shape':'ellipse'}},
  {selector:'node[kind="recall"]', style:{'background-color':'#C9654C','background-image':RECALL_IMG,'background-width':'56%','background-height':'56%','background-image-crossorigin':'null','shape':'round-rectangle','width':54,'height':54,'border-width':3,'border-color':'#FFFFFF','color':'#8E3B28','font-weight':800,'font-size':13,'z-index':30,'underlay-color':'#C9654C','underlay-padding':9,'underlay-opacity':.16,'underlay-shape':'round-rectangle'}},
  {selector:'node[kind="family"]', style:{'width':'data(size)','height':'data(size)','background-color':'#B3AEA4','border-width':2,'border-color':'#FFFFFF'}},
  {selector:'node[kind="family"][ft="retail"]', style:{'background-color':'#E3AE62'}},
  {selector:'node[kind="family"][ft="big"]', style:{'background-color':'#8FAAC8'}},
  {selector:'node[kind="country"]', style:{'background-color':'#FFFFFF','border-width':2,'border-color':'#B3AEA4','width':12,'height':12,'font-size':11,'font-weight':600,'color':'#5F5A52','text-margin-y':4}},
  /* countries with a flag (nav lot, 11/12): a small square-cornered flag, never a disc like the brands */
  {selector:'node[kind="country"][cflag]', style:{'shape':'round-rectangle','width':26,'height':19.5,'background-image':'data(cflag)','background-fit':'cover','background-clip':'node','background-image-crossorigin':'null','background-color':'#FFFFFF','border-width':1,'border-color':'#B3AEA4','font-size':11.5,'font-weight':700,'text-margin-y':5}},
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
  /* brand page: the brand in the middle, linked to its plants */
  {selector:'node.me', style:{'width':66,'height':66,'font-size':15,'font-weight':800,'z-index':40,'text-margin-y':8}},
  {selector:'node.tag.me', style:{'width':'data(tagw)','height':38,'font-size':15,'background-color':'#FFFFFF','border-width':3,'border-color':'#3F5E45','color':'#2F3A2F'}},
  {selector:'node.tag[logo].me', style:{'width':66,'height':66,'padding':11,'border-width':5}},
  {selector:'edge[kind="bp"]', style:{'width':3,'line-color':'#3F5E45','opacity':.45,'curve-style':'straight'}},
  /* wide wordmarks (nav lot, 11/12): a plate of their shape, so the word stays readable */
  {selector:'node.tag[logo].wide', style:{'shape':'round-rectangle','width':80,'height':36,'padding':5}},
  {selector:'node.tag[logo].wide.me', style:{'width':124,'height':54,'padding':8}},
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
  const c5 = lv(5); c5.forEach(n => { pos[n.id()] = {x: 0, y: 0}; });   /* brand page: the brand in the middle */
  const c4 = lv(4), r4x = c5.length ? 165*Math.min(1.7, Math.max(1, asp)) : 80, r4y = c5.length ? 150*Math.max(1, 1/asp) : 80;
  c4.forEach((n,i) => { const a = 2*Math.PI*i/c4.length - Math.PI/2 + (c5.length ? Math.PI/c4.length : 0), one = c4.length === 1 && !c5.length; pos[n.id()] = {x: one ? 0 : r4x*Math.cos(a), y: one ? 0 : r4y*Math.sin(a)}; });
  const c3 = lv(3); c3.forEach((n,i) => { pos[n.id()] = {x: (i - (c3.length-1)/2)*90, y: -105}; });
  const fams = lv(2), brands = netMode === 'brands';
  const ry = Math.max((brands ? 235 : 210) + (c5.length ? 80 : 0), c5.length ? r4y + 130 : 0), rx = Math.max(ry*asp*0.95, c5.length ? r4x + 140 : 0);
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
    netMode = b.dataset.mode; store.set('sp-netmode2', netMode);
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
  centers.forEach(c => els.push({data:{id:c.id, label:c.label, level:c.level||4, kind:c.kind, ...(c.img ? {img:c.img} : {}), ...(c.data || {})}, classes: c.cls || ''}));
  fams.forEach(([name,n]) => {
    const d = {id:'f:'+name, label:name, level:2, kind:'family', ft:famType(name), size: 20 + 36*Math.sqrt(Math.max(n,0.3)/maxF), tagw: Math.min(150, 24 + String(name).length * 7.4)};
    if(imgs[name]) d.img = imgs[name];
    const lg = logoSrc(name); if(lg) d.logo = lg;
    const bk = opts.nolink && opts.nolink.has(name) ? '' : (opts.keys && opts.keys[name]) || brandKey(name); if(bk) d.bkey = bk;
    const cls = [];
    if(opts.ghosts && opts.ghosts.has(name)) cls.push('ghost');
    if(opts.status){ const s = opts.status(name); if(s) cls.push(s); }
    els.push({data:d, classes: cls.join(' ')});
  });
  countries.forEach(([name]) => { const fu = flagUrl(CC_BY_NAME[name] || name); els.push({data:{id:'c:'+name, label:name, level:1, kind:'country', ...(fu ? {cflag: fu} : {})}}); });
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
  /* wide wordmarks: a plate instead of a disc (WIDE) */
  const cyNow = cy;
  cy.nodes('[logo]').forEach(n => { const im = new Image(); im.onload = () => { if(cy === cyNow && !cyNow.destroyed() && im.naturalWidth / (im.naturalHeight || 1) >= WIDE) n.addClass('wide'); }; im.src = n.data('logo'); });
  cy.nodes().positions(() => ({x:0, y:0}));
  applyMode(true);
  cy.on('mouseover', 'node', e => { const nb = e.target.closedNeighborhood(); cy.batch(() => { cy.elements().addClass('faded'); nb.removeClass('faded'); nb.connectedNodes().removeClass('faded'); }); });
  cy.on('mouseout', 'node', () => cy.elements().removeClass('faded'));
  cy.on('tap', 'node[kind="plant"]', e => { const id = e.target.id().replace(/^p:/,''); const h = '#/plant/'+encodeURIComponent(id); if(location.hash !== h) location.hash = h; });
  cy.on('tap', 'node[kind="family"]', e => { const k = e.target.data('bkey'); if(!k) return; const h = brandHref(k); if(location.hash !== h) location.hash = h; });
  cy.on('mouseover', 'node', e => { el.style.cursor = e.target.data('kind') === 'plant' || e.target.data('bkey') ? 'pointer' : ''; });
  cy.on('mouseout', 'node', () => { el.style.cursor = ''; });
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
      <div class="where">${where.slice(0,3).map(c => flag(c) + esc(country(c))).join(', ')}${where.length > 3 ? ` +${where.length-3}` : ''}${showPlant && p.plant ? ` · <span class="wpl">${esc(plantShort(p.plant, p.plant_name))}</span>` : ''}</div>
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
/* the first screen is two doors onto the same graph, both answering at once (no profile to pick, a visitor
   sees a computed result without a click). Left, for quality teams: the rings of one real recall, live (4157, the one
   the project texts use). Right, in the shop: one real pack from the plant of that same recall, what a scan
   gives (the plant, the other brands it packs for). The video moves below the doors. */
const DOOR_RECALL = '4157', DOOR_PACK = '3560070502394';
function hero(){
  return `<section class="hero hero2">
    <div class="h2-top">
      <div><div class="eyebrow"><i data-eb="hero.eyebrow"></i>${T('hero.eyebrow')}</div>
        <h1 class="${heroFit()}">${T('hero.title_html')}</h1></div>
      <div class="h2-lead"><p class="lead">${T('hero.lead_html')}</p>
        <p class="hero-verify"><a href="/static/verify.html">${T('hero.verify')} →</a></p></div>
    </div>
    <div class="doors">
      <article class="door door-pro" id="door-pro" aria-busy="true">
        <div class="door-h"><div class="eyebrow"><i data-eb="door.pro_eb"></i>${T('door.pro_eb')}</div><h2 class="door-t">${T('door.pro_title')}</h2></div>
        <div class="door-b"><div class="door-skel" aria-hidden="true"></div></div>
        <div class="door-acts"><a class="btn primary" href="#/recall/${DOOR_RECALL}">${T('door.pro_cta')} ${ICON_ARROW}</a><a class="lnkbtn" href="#/assortment">${T('footer.pros')}</a></div>
      </article>
      <article class="door door-shop" id="door-shop" aria-busy="true">
        <img class="door-mascot" src="/static/assets/whopakit-symbol.svg" alt="" width="104" height="128" decoding="async">
        <div class="door-h"><div class="eyebrow"><i data-eb="scan.home_eyebrow"></i>${T('scan.home_eyebrow')}</div><h2 class="door-t">${T('scan.home_title')}</h2></div>
        <div class="door-b"><div class="door-skel" aria-hidden="true"></div></div>
        <div class="door-acts"><button type="button" class="btn primary" data-scan="camera">${ICON_SCAN}<span>${T('scan.cta')}</span></button>
          <span class="door-alt"><button type="button" class="lnkbtn" data-scan="type">${T('scan.type')}</button><button type="button" class="lnkbtn" data-scan="photo">${T('scan.photo_short')}</button><button type="button" class="lnkbtn sb-install" data-install>${T('scan.install')}</button></span></div>
      </article>
    </div>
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
/* the demo video, below the doors */
const homeVideo = () => `<section class="homevid"><div class="hv-tx"><div class="eyebrow"><i data-eb="door.video_eb"></i>${T('door.video_eb')}</div><h2>${T('door.video_h')}</h2></div>
  <div class="hero-art hero-video"><video controls playsinline preload="none" poster="/static/media/same-plant-demo-poster.jpg?v=5" aria-label="${T('door.video_h')}"><source src="/static/media/same-plant-demo-web.mp4?v=7" type="video/mp4"></video></div></section>`;
/* left door: the rings of the recall, a row per ring that holds products; the recall itself on top */
async function doorPro(){
  const box = document.querySelector('#door-pro .door-b');
  if(!box) return;
  let j = null, b = null;
  try{ [j, b] = await Promise.all([ringsGet(DOOR_RECALL), recallBase(DOOR_RECALL)]); }catch(e){ j = null; }
  if(!document.body.contains(box)) return;
  const el = box.closest('.door'); el.setAttribute('aria-busy', 'false');
  const rings = j && j.data ? algList(j.data.rings).slice().sort((a, c) => a.ring - c.ring) : [];
  if(!rings.some(r => r.counts && r.counts.products)){ box.remove(); return; }
  const r = b && b.data && b.data.recall, href = '#/recall/' + DOOR_RECALL;
  const rec = r ? `<a class="door-rec" href="${href}"><span class="dr-img">${pimg(r.image)}</span><span class="dr-tx"><small>${noticeLine(r)}</small><b>${ntitle(r)}</b><i lang="${esc(noticeLang(r))}">${esc(cap(r.reason))}</i></span></a>` : '';
  const rows = rings.filter(x => x.counts && x.counts.products).map(x => { const n = x.counts.products;
    return `<li class="rg-k${x.ring}"><a href="${href}"><span class="rg-n">${x.ring}</span><span class="dw-name">${TR('rg.name_' + x.ring)}</span><span class="dw-n"><b data-count="${n}">${fmt(n)}</b> ${lbl(n, 'products')}</span>${ringForce(x.ring)}</a></li>`; }).join('');
  const f1 = RING_FORCE[1], meas = f1 && f1.x ? `<p class="door-meas"><b>${T('door.pro_meas_b', {x: Math.round(f1.x)})}</b> ${T('door.pro_meas')}</p>` : '';
  box.innerHTML = `${rec}<div class="door-rg"><figure class="door-fig">${ringsTarget(rings)}</figure><ol class="door-rows">${rows}</ol></div>${meas}`;
  box.querySelectorAll('.rg-b').forEach(g => { g.removeAttribute('tabindex'); g.removeAttribute('role'); g.addEventListener('click', () => { location.hash = href; }); });
  countUp(box);
}
/* right door: one real pack, what a scan gives: the plant behind it and the other brands that plant packs for */
async function doorShop(){
  const box = document.querySelector('#door-shop .door-b');
  if(!box) return;
  let j = null;
  try{ j = await api('/api/product/' + DOOR_PACK); }catch(e){ j = null; }
  if(!document.body.contains(box)) return;
  box.closest('.door').setAttribute('aria-busy', 'false');
  const d = j && j.data, p = d && d.product, pl = d && algList(d.plants)[0];
  if(!p || !pl){ box.remove(); return; }
  /* the other brands: not the pack's own brand nor its variants (Carrefour: CMI, Groupe Carrefour), not the plant's own name */
  const own = new Set(algList(p.brands).map(x => brandKey(x))), plw = [...String(pl.name || '').toLowerCase().split(/\s+/), ...algList(p.brands).flatMap(x => String(x).toLowerCase().split(/\s+/))].filter(w => w.length > 3);
  const seen = new Set(), brands = [];
  algList(d.sisters).forEach(s => algList(s.brands).forEach(x => { const k = brandKey(x), lx = String(x).toLowerCase();
    if(!k || own.has(k) || seen.has(k) || NOBRAND.test(String(x).trim()) || plw.some(w => lx.includes(w)) || /^groupe\s/i.test(x)) return; seen.add(k); brands.push(x); }));
  const shown = brands.slice(0, 6), more = Math.max(0, (Number(pl.families) || 0) - shown.length - own.size);
  box.innerHTML = `<a class="door-pack" href="#/product/${DOOR_PACK}"><span class="dp-img">${pimg(p.image).replace(' loading="lazy"', ' fetchpriority="high"')}</span>
      <span class="dp-tx"><small>${T('door.shop_ex')}</small><b>${esc(cap(p.name))}</b><span class="chips">${algList(p.brands).slice(0, 1).map(x => chip(x)).join('')}</span></span></a>
    <div class="dp-plant">${picon('sm')}<span><small>${T('product.made_eyebrow')}</small>${plantName(pl.code, pl.name, pl.town, {href: '#/plant/' + encodeURIComponent(pl.code)})}</span></div>
    <div class="dp-sis"><small>${T('door.shop_packs')}</small><div class="chips">${shown.map(x => chip(x)).join('')}${more ? `<span class="chip dp-more">${T('door.more_fam', {n: more})}</span>` : ''}</div></div>
    ${pl.recalls ? `<p class="dp-rec"><b>${cnt(pl.recalls, 'recalls')}</b> ${T('door.at_plant')}</p>` : ''}`;
  /* the same count as the plant page: its notices by oval mark and by barcode (the product answer counts the first only) */
  if(pl.recalls) api('/api/plant/' + encodeURIComponent(pl.code) + '?lang=' + encodeURIComponent(I.lang())).then(pj => {
    const n = Math.max(Number(pl.recalls) || 0, algList(pj && pj.data && pj.data.recalls).length), b = box.querySelector('.dp-rec b');
    if(b && n > Number(pl.recalls)) b.innerHTML = cnt(n, 'recalls');
  }).catch(() => {});
}
function rcard(r){
  return `<a class="card rcard" href="#/recall/${encodeURIComponent(r.id)}">
    <div class="ph-wrap">${pimg(r.image)}${imgCredit(r.image, r.authority)}</div>
    <div class="body"><div class="meta"><span class="mono">${flag(r.country || 'FR')}${fdate(r.date)}</span><span class="pl">${(r.plants||[]).length ? picon('xs') : ''}${(r.plants||[]).slice(0,1).map(c => esc(plantShort(c))).join('')}</span></div>
      <div class="title">${ntitle(r)}</div><div class="reason" lang="${esc(noticeLang(r))}">${esc(cap(r.reason))}</div>
      <div class="stats3"><div class="mini pink"><b>${fmt(r.siblings)}</b><span>${lbl(r.siblings,'sisters')}</span></div><div class="mini"><b>${fmt(r.families)}</b><span>${lbl(r.families,'families')}</span></div><div class="mini"><b>${fmt(r.countries)}</b><span>${lbl(r.countries,'countries')}</span></div></div>
    </div></a>`;
}
/* ---------- recalls from every European authority: country chips (flag, count), link chips, newest first ---------- */
const euState = {country: '', link: '', offset: 0, rows: [], seq: 0};
const LINK_CHIPS = [['', 'eu.link_all'], ['graph', 'eu.link_graph'], ['barcode', 'link.barcode'], ['health_mark', 'link.health_mark'], ['brand_name', 'link.brand_name'], ['photo', 'link.photo']];
const euRow = r => `<a class="list-item eurow" href="#/recall/${encodeURIComponent(r.id)}"><div class="d">${noticeLine(r)}<span class="lks">${linkBadges(r.link)}</span></div>
  <div class="t">${ntitle(r)}</div>${r.link === 'brand_name' && algList(r.brands_named).length ? `<div class="r">${T('eu.names', {brands: algList(r.brands_named).join(', ')})}</div>` : ''}</a>`;
const linkCount = (rows, k) => rows.reduce((n, x) => { const l = String(x.link || ''); return n + (!k || (k === 'graph' ? !/^(brand_name|likely_product)$/.test(l) : k === 'photo' ? /photo/.test(l) : k === 'brand_name' ? l === k : l.includes(k)) ? Number(x.n) || 0 : 0); }, 0);
function euQs(st){ const p = new URLSearchParams(); if(st.country) p.set('country', st.country); if(st.link) p.set('link', st.link); const q = p.toString(); return q ? '?' + q : ''; }
async function euLoad(append){
  const box = document.getElementById('eu'); if(!box) return;
  const st = euState, seq = ++st.seq;
  /* an API without the European notices (older server, static copy) answers /api/stats without recall_countries_n: no section, no 404 */
  let sa = null; try{ sa = await statsAll(); }catch(e){ sa = null; }
  if(seq !== st.seq || !document.body.contains(box)) return;
  if(!sa || sa.recall_countries_n == null){ box.hidden = true; return; }
  const qs = new URLSearchParams({limit: 20, offset: append ? st.offset : 0});
  if(st.country) qs.set('country', st.country); if(st.link) qs.set('link', st.link);
  box.setAttribute('aria-busy', 'true');
  let j = null; try{ j = await api('/api/recalls?' + qs); }catch(e){ j = null; }
  if(seq !== st.seq || !document.body.contains(box)) return;
  box.setAttribute('aria-busy', 'false');
  if(!j || !j.data || !Array.isArray(j.data.recalls)){ box.hidden = true; return; }   /* older API or static copy: no section */
  const d = j.data;
  st.rows = append ? st.rows.concat(d.recalls) : d.recalls; st.offset = st.rows.length;
  const cc = algList(d.by_country).filter(c => c.code), all = cc.reduce((n, c) => n + (Number(c.n) || 0), 0);
  let nCountries = st.allCountries || (!st.link && !st.country ? cc.filter(c => c.code !== 'EU').length : 0);   /* EU = RASFF, not a country */
  if(!nCountries){ try{ nCountries = Number((await statsAll()).recall_countries_n) || cc.length; }catch(e){ nCountries = cc.length; } }
  if(seq !== st.seq || !document.body.contains(box)) return;
  st.allCountries = nCountries;
  const chip = (code, label, n, on) => `<button type="button" class="cchip${on ? ' on' : ''}" data-cc="${esc(code)}" aria-pressed="${on}">${code ? flag(code) : ''}<span>${esc(label)}</span><b>${fmt(n)}</b></button>`;
  const lchip = ([k, key]) => { const n = linkCount(algList(d.by_link), k); return `<button type="button" class="fchip lchip${st.link === k ? ' on' : ''}" data-lk="${esc(k)}" aria-pressed="${st.link === k}"${n || st.link === k ? '' : ' disabled'}>${T(key)} <b>${fmt(n)}</b></button>`; };
  box.innerHTML = `<div class="shead"><div><div class="eyebrow"><i data-eb="eu.eyebrow"></i>${T('eu.eyebrow')}</div><h2>${T('eu.title', {n: nCountries})}</h2><p>${T('eu.intro')}</p></div></div>
    <div class="cchips" role="group" aria-label="${T('eu.by_country')}">${chip('', t('eu.all_countries'), all, !st.country)}${cc.map(c => chip(c.code, country(c.code), c.n, st.country === c.code)).join('')}</div>
    <div class="fchips lchips" role="group" aria-label="${T('eu.by_link')}">${LINK_CHIPS.map(lchip).join('')}</div>
    <p class="eu-n" role="status">${T('eu.count', {n: Number(d.total) || 0})}</p>
    ${st.rows.length ? `<div class="card pv-rlist eu-list">${st.rows.map(euRow).join('')}</div>` : `<div class="empty">${T('eu.none')}</div>`}
    ${st.rows.length < (Number(d.total) || 0) ? `<div class="more"><button class="btn sm" type="button" data-eumore>${T('eu.more', {n: Math.min(20, d.total - st.rows.length)})}</button></div>` : ''}`;
  const set = g => { Object.assign(st, g); try{ history.replaceState(history.state, '', location.pathname + location.search + '#/recalls' + euQs(st)); }catch(e){} euLoad(false); };
  box.querySelectorAll('[data-cc]').forEach(b => b.addEventListener('click', () => set({country: b.dataset.cc})));
  box.querySelectorAll('[data-lk]').forEach(b => b.addEventListener('click', () => set({link: b.dataset.lk})));
  const m = box.querySelector('[data-eumore]'); if(m) m.addEventListener('click', () => euLoad(true));
}
async function viewRecalls(qs){
  setTab('recalls');
  loading(t('recalls.loading'));
  const j = await api('/api/recalls/top?limit=40');
  const all = j.data.recalls, feat = all.find(r => r.featured);
  /* one card per plant: the top list repeats the big plants, keep the first (largest) recall of each plant */
  const seenPl = new Set((feat && feat.plants) || []);
  const rest = all.filter(r => { if(r === feat) return false; const pl = r.plants || []; if(pl.some(c => seenPl.has(c))) return false; pl.forEach(c => seenPl.add(c)); return true; });
  const featured = feat ? `<a class="card featured" href="#/recall/${encodeURIComponent(feat.id)}">
      <div class="ph-wrap">${pimg(feat.image)}${imgCredit(feat.image, feat.authority)}<span class="tag">${T('recalls.demo')}</span></div>
      <div class="body"><div class="eyebrow"><i style="background:var(--red);box-shadow:0 0 0 4px var(--red-a)"></i>${noticeLine(feat)}</div>
        <div class="title">${ntitle(feat)}</div><div class="reason" lang="${esc(noticeLang(feat))}" style="color:var(--text-2)">${esc(cap(feat.reason))}</div>
        <div class="ovrow">${(feat.plants||[]).length ? picon('sm') : ''}${(feat.plants||[]).map(p => plantName(p)).join(' ')}</div>
        <div class="stats3"><div class="mini pink"><b>${fmt(feat.siblings)}</b><span>${lbl(feat.siblings,'sisters')}</span></div><div class="mini"><b>${fmt(feat.families)}</b><span>${lbl(feat.families,'families')}</span></div><div class="mini"><b>${fmt(feat.countries)}</b><span>${lbl(feat.countries,'countries')}</span></div></div>
      </div></a>` : '';
  const SHOW = 3;
  view.innerHTML = wrap(`${hero()}${homeVideo()}
    <div class="shead"><div><div class="eyebrow"><i data-eb="recalls.eyebrow"></i>${T('recalls.eyebrow')}</div><h2>${T('recalls.title')}</h2>
      <p>${T('recalls.intro')}</p></div></div>
    ${caution(T('caution.list_strong'), T('caution.list_rest'))}
    <div style="height:16px"></div>${featured}
    <div class="grid g3" id="rgrid">${rest.slice(0, SHOW).map(rcard).join('')}</div>
    ${rest.length > SHOW ? `<div class="more"><button class="btn" type="button" id="rmore">${T('list.all_recalls', {n: rest.length + (feat ? 1 : 0)})}</button></div>` : ''}
    ${terminal(j.queries)}
    <section class="eu-sec" id="eu" aria-busy="true"></section>
    <div id="bthome"></div>
    ${mcpSection()}`);
  fillCounters();
  doorPro(); doorShop();
  wireMcp();
  backtest().then(bj => { const el = document.getElementById('bthome'); if(el && bj){ try{ el.innerHTML = btSection(bj); countIn(el); }catch(e){ console.warn(e); } } });
  const b = $('#rmore'); if(b) b.addEventListener('click', () => { $('#rgrid').innerHTML = rest.map(rcard).join(''); b.parentNode.remove(); });
  const p = new URLSearchParams(qs || ''), c0 = (p.get('country') || '').toUpperCase().replace(/[^A-Z]/g, '').slice(0, 2), l0 = p.get('link') || '';
  Object.assign(euState, {country: c0, link: LINK_CHIPS.some(x => x[0] === l0) ? l0 : '', offset: 0, rows: [], allCountries: 0});
  euLoad(false).then(() => { if(qs){ const el = document.getElementById('eu'); if(el) el.scrollIntoView({block: 'start'}); } });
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
/* a method text, closed under an asterisk */
const astNote = html => `<details class="astn"><summary><span class="rg-ast" aria-hidden="true">*</span>${TR('go.how')}</summary><p>${html}</p></details>`;
/* "Go further": the filters and the what-if, closed by default (open when the URL carries a filter) */
const goFurther = (r, f) => `<details class="gofar" id="gofar"${filtOn(f) ? ' open' : ''}><summary><span class="gf-t">${TR('go.title')}</span><span class="gf-s">${TR('go.sub')}</span><span class="rg-chev" aria-hidden="true"></span></summary>
    <div class="gf-b">${filterBar(r)}<div class="rg-wib"></div></div></details>`;
/* per recall: the sister-product figures of the list (for the big figure of the rings) and the "what happened next" card */
const recallSis = {}, nextHtml = {}, ringsLast = {};
function sisOf(d, c, f){
  if(!c.v2) return null;
  const days = d.siblings.filter(s => s._st === 'later' && s._days != null).map(s => s._days);
  const w90 = days.filter(x => x <= 90), rest = days.filter(x => x > 90);
  return {total: c.total, shown: c.shown, check: c.check, later: c.later, within: w90.length, wmax: w90.length ? Math.max(...w90) : null,
    rest: Math.max(0, c.later - w90.length), rknown: rest.length, rmin: rest.length ? Math.min(...rest) : null, rmax: rest.length ? Math.max(...rest) : null,
    asof: f.asof, country: f.country, plants: d.plants.map(p => p.code)};
}
function filterBar(r){
  const rd = String(r.date || '').slice(0, 10), today = isoDay(new Date());
  const presets = [[rd, 'filt.recall_day'], [addDays(rd, 7), 'filt.week'], [addMonth(rd), 'filt.month'], ['', 'filt.today']];
  return `<section class="card filt" id="filt" aria-busy="false">
    <div class="fg fg-date"><label class="fl" for="f-asof">${T('filt.asof')}</label>
      <input type="date" id="f-asof" min="${esc(rd)}" max="${today}" title="${T('filt.asof_title')}">
      <div class="fchips" role="group" aria-label="${T('filt.asof')}">${presets.map(([v, k]) => `<button type="button" class="fchip" data-asof="${esc(v)}" aria-pressed="false"${v && v >= today ? ' disabled' : ''}>${T(k)}</button>`).join('')}</div></div>
    <div class="fg fg-country"><label class="fl" for="f-country">${T('filt.country')}</label><select id="f-country"></select></div>
    ${astNote(T('filt.hint_html'))}
    <p class="fnote" id="f-note" role="status" hidden>${T('filt.note')}</p>
  </section>`;
}
/* fix2 (11/12): the brand families of the sister products, counted one way for the plant line and the graph:
   "Sans marque" (and its translations) and the products with no brand are one family, not two */
const sibFams = s => { const b = algList(s && s.brands).map(x => NOBRAND.test(String(x).trim()) ? t('brand.none') : x); return b.length ? [...new Set(b)] : [t('brand.none')]; };
const sibFamCount = sibs => new Set(algList(sibs).flatMap(sibFams)).size;
/* everything the filters change: figures, story line, graph, list and Cypher. Returns the figures, for the next animation */
function renderRecallDyn(box, j, f, id, prev, actx){
  const d = j.data;
  markSiblings(d, id);
  const c = recallCounts(d);
  const famCounts = {}, ownerOf = {}, links = [], imgs = {}, famRank = {};
  const RK = {before: 2, own: 2, later: 1, check: 0};
  d.siblings.forEach(s => {
    const fams = sibFams(s);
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
  const centers = [{id:'r', label:t('leg.recall'), kind:'recall', level:3, img: imgNd(d.recall.image) ? '' : imgShown(d.recall.image)}, ...d.plants.map(p => ({id:'p:'+p.code, label:plantLabel(p.code, p.name), kind:'plant', level:4}))];
  const extra = d.plants.map(p => ({id:'r>'+p.code, source:'r', target:'p:'+p.code, kind:'rp'}));
  /* the demonstration first: recalled later, then already recalled, then to check; products with a photo first in each group */
  const ORD = {later: 0, before: 1, own: 1, check: 2};
  const sibs = d.siblings.map((s, i) => [s, i]).sort((a, b) => (ORD[a[0]._st] - ORD[b[0]._st]) || ((a[0].image ? 0 : 1) - (b[0].image ? 0 : 1)) || (a[1] - b[1])).map(x => x[0]);
  const capped = c.total > c.shown, nf = Object.keys(famCounts).length;
  const netSub = capped ? T('recall.net_sub_capped', {n: c.shown, products: I.raw(cnt(c.total,'products')), families: I.raw(cnt(nf,'families'))})
                        : T('recall.net_sub', {products: I.raw(cnt(c.shown,'products')), families: I.raw(cnt(nf,'families'))});
  const listN = !c.v2 ? `<span class="n">${fmt(c.shown)}${c.shown >= 200 ? '+' : ''}</span>`
    : capped ? `<span class="n cap" data-sisl>${T('recall.list_count', {sisters: I.raw(cnt(c.total,'sisters')), n: c.shown})}</span>` : `<span class="n" data-sisl>${fmt(c.total)}</span>`;
  const legend = LEG.recall + LEG.plant + (c.v2 ? LEG.before + LEG.later : LEG.red) + LEG.check + LEG.retail + LEG.big + LEG.country;
  const others = d.other_notices || [];
  /* fix-rappel (11/12): the answer first. No big cards nor story line (the rings lede says it, with the list's figures),
     the warning once at the top (shown here only when the rings are not), the list before the graph; the other notices
     and the Cypher go below "Go further" (#rdtail) */
  const tail = document.getElementById('rdtail') || box;
  const termOpen = !!tail.querySelector('details.term[open]');
  recallSis[id] = sisOf(d, c, f);
  const tailHtml = `${others.length ? `<div style="height:40px"></div><div class="h3">${T('recall.others_h')}${listSrc(others)} <span class="n">${others.length}</span></div>
      <div class="card" style="padding:4px 22px"><div class="grid g2" style="gap:0 40px">${others.map(o => `<a class="list-item" href="#/recall/${encodeURIComponent(o.id)}"><div class="d">${flag(o.country || 'FR')}${fdate(o.date)}</div><div class="t">${ntitle(o, {badge: !listLangs(others)})}</div></a>`).join('')}</div></div>` : ''}
    ${terminal(j.queries)}`;
  box.innerHTML = `${allergenCard(actx !== undefined ? actx : d.allergen_context, id)}
    <div class="rcaut">${caution(T('caution.recall_strong'), T('caution.recall_rest'))}</div>
    <div class="shead rd-sis"><div><div class="eyebrow"><i data-eb="recall.sisters_eyebrow"></i>${T('recall.sisters_eyebrow')}</div><h2>${T('recall.sisters_title')}</h2></div></div>
    ${d.recalled.length ? `<div class="h3">${T('recall.found_h')}</div><div class="grid g4 prods" style="margin-bottom:28px">${d.recalled.map(p => pcard(p, 'self')).join('')}</div>` : ''}
    <div class="h3">${T('recall.same_plant_h')} ${listN}</div>
    ${sibs.length ? prodGrid(sibs, 'sib', d.plants.length > 1, 16, c.total) : `<div class="empty">${T('filt.none')}</div>`}
    <div style="height:34px"></div>
    ${netCard(T('recall.net_title'), netSub, legend)}
    <div id="nextc">${nextHtml[id] || ''}</div>
    ${tail === box ? tailHtml : ''}`;
  if(tail !== box) tail.innerHTML = tailHtml;
  if(termOpen){ const tm = tail.querySelector('details.term'); if(tm) tm.open = true; }
  ringsLedeSync(id);
  countUp(box);
  buildGraph(box.querySelector('#graph'), centers, famCounts, links, extra, {imgs, keep, max: 26, status: famStatus});
  cy.edges('[kind="pf"]').forEach(e => { const tg = e.target(); if(tg.hasClass('hit')) e.addClass('hit'); else if(tg.hasClass('later')) e.addClass('later'); });
  return c.v2 ? {self: d.recalled.length || 1, before: c.before, later: c.later, check: c.check} : {self: d.recalled.length || 1, red: c.red, check: c.check};
}
/* a notice that only names a brand (or only suggests products from its pack photo): no plant, no sister products */
const ICON_INFO = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.6v.4"/></svg>';
const famChips = fams => fams.map(f => `<a class="chip ${famType(f.name)}" href="${brandHref(f.key)}">${esc(f.name)}</a>`).join(' ');
function likelySection(d){
  const likely = algList(d.likely_products).filter(p => p.code);
  if(!likely.length) return '';
  return `<section class="pv-sec likely"><div class="h3">${T('recall.likely_h')} <span class="n">${fmt(likely.length)}</span></div><p class="bonly-s">${T('recall.likely_sub')}</p>
    <div class="grid g4 prods">${likely.map(p => pcard(p, '')).join('')}</div></section>`;
}
function brandOnlyCard(d){
  const fams = algList(d.names_brands).filter(f => f.key);
  return `<section class="card bonly">
    <div class="bonly-h">${ICON_INFO}<p>${fams.length ? T('recall.brand_only', {n: fams.length, brand: fams.map(f => f.name).join(', ')}) : T('recall.no_link')}</p></div>
    ${fams.length ? `<div class="bonly-fams">${famChips(fams)}</div><p class="bonly-s">${T('recall.brand_only_sub')}</p>` : ''}
  </section>${likelySection(d)}`;
}
/* ---------- the rings around a recall (store v10) ----------
   A recall is one point. Ring 0: the barcodes it lists (1 hop). Ring 1: same plant (2 hops, 3 through a recalled
   product). Ring 2: same contaminated ingredient (2 to 6 hops: IS_A*0..4 between the ingredient the notice names and
   the one a product lists). Ring 3: same corporate group (4 hops or more, through the plant operator or the owner of
   the recalled brand). The rings are exclusive (a product counts once, in the nearest ring) and come from
   /api/recall/<id>/rings in strict mode (links read in the notice text or in a register, no name match). A notice
   limited to one plant ("only packs marked FR 25.155.001 CE") starts the rings from that plant only: the answer's
   field scope names the plants of the same barcode it leaves out, and the head of the section says so.
   Each ring is a lead with a measured strength, never a verdict: RING_FORCE comes from ring3_backtest.py over all
   French notices (anneau3/RAPPORT.md), the same figures for every recall; ring 2 per episode from recheck_tiers.py.
   "What if this plant were recalled?" calls /api/whatif/plant/<code>: a fictitious Recall written in a Relate
   transaction, its rings read inside it, then ROLLBACK, with the store counts before, inside and after.
   An API without the v10 layers (no Ingredient label in /api/stats) has neither route: never ask it, no 404 in the console. */
const RING_FORCE = {   /* ring3_backtest.py on store v10 (strict), RappelConso 2021 to 2026, 90 days, 95% bootstrap interval,
                          one count per episode (same hazard within 7 days, same lot or same product = one episode);
                          ring 2 per episode: explore/recheck_tiers.py, the trigger's wave taken out for every product,
                          oh = recalls for another hazard than the trigger's only */
  1: {level: 3, x: 4.08, lo: 3.47, hi: 4.72, raw: 8.32},                  /* ring 1: new episode at the same plant */
  2: {level: 2, x: 2.88, lo: 1.38, hi: 5.12, ep: 1.72, eplo: 1.23, ephi: 2.33, oh: 1.41},   /* contaminants: one wave, then about 1.7 times */
  3: {level: 0, x: 1.05, lo: 0.81, hi: 1.49, raw: 1.10}                   /* no signal, raw or per episode */
};
/* English text when a cached dictionary does not have the keys yet (static/i18n/*.json carry them) */
const RG_EN = {
  'rg.eyebrow': 'Rings around this recall', 'rg.title': 'Who else should check?',
  'rg.lead': 'A recall is one point. Whopakit draws rings around it: same plant (2 hops), same ingredient (up to 6), same group (4 or more). Each ring is a lead with a measured strength, never a verdict.',
  'rg.fig_cap': 'Products in each ring. A product counts once, in the nearest ring.',
  'rg.band_aria': 'Ring {k}, {name}: {n}', 'rg.fs1': 'strong', 'rg.fs2': 'moderate', 'rg.fs3': 'context',
  'rg.name_0': 'Same barcode', 'rg.name_1': 'Same plant', 'rg.name_2': 'Same ingredient', 'rg.name_3': 'Same group',
  'rg.rule_0': 'The products whose barcode the notice lists. 1 hop.',
  'rg.rule_1': 'Other products made at a plant the notice names. 2 hops, 3 through a recalled product.',
  'rg.rule_2': 'Products that list the contaminated ingredient the notice names, or a kind of it. 2 to 6 hops.',
  'rg.rule_3': 'Products of the other plants and brands of the group that runs the plant or owns the recalled brand. 4 hops or more.',
  'rg.f0': 'The notice itself', 'rg.f1': 'Strong lead, about {x} times', 'rg.f2': 'Moderate lead, about {x} times', 'rg.f3': 'Context, not a signal',
  'rg.f1_sub': 'Measured over all French notices since 2021, one count per episode: after a first recall, the same plant gets a notice from a new episode within 90 days {x} times as often as similar plants (95% interval {lo} to {hi}). Counting every notice, {raw} times: many follow-ups belong to the same episode.',
  'rg.f2_sub': 'Products that list a contaminated ingredient named in a notice are recalled {x} times as often within 90 days (95% interval {lo} to {hi}), mostly the 2021 ethylene oxide wave. With that wave set aside for every product, one count per episode: {ep} times ({eplo} to {ephi}), partly because these products are also recalled more often for other hazards ({oh} times). Check them now.',
  'rg.f3_sub': 'No measurable signal, one count per episode: the other plants of a group get a notice within 90 days as often as similar plants outside it ({x} times, 95% interval {lo} to {hi}). The group shows who runs the plant, not which plant comes next.',
  'rg.own': 'Already recalled on their own: {before} before this notice, {later} later. The others: to check.',
  'rg.own_asof': 'Already recalled on their own up to {date}: {before} before this notice, {later} later. The others: to check.',
  'rg.own_none': 'None recalled on its own: to check.',
  'rg.through': 'Through', 'rg.via_operator': 'runs the plant', 'rg.via_owner': 'owns the recalled brand',
  'rg.note_0': 'The notice lists no barcode found in the graph.',
  'rg.note_1': 'The notice names no plant of the graph (no health mark, no recalled product with a known plant).',
  'rg.note_2': 'The notice names no contaminated ingredient in its text (strict links only).',
  'rg.note_2a': 'The notice names an undeclared allergen or a class word, not a contaminated ingredient.',
  'rg.note_3': 'No corporate group known behind the plant or the brand (independent company, own label, or operator missing from the official lists).',
  'rg.ex': 'Examples: {n} of {total}', 'rg.st_before': 'recalled before', 'rg.st_later': 'recalled later', 'rg.st_check': 'to check',
  'rg.k_group': 'Group',
  'rg.ovs_note': 'This notice only concerns packs marked {marks}. The rings also follow {plants}, reached through the barcode in Open Food Facts: the notice says its packs are not concerned.',
  'rg.scope_marks': 'This notice only concerns packs marked {marks}.',
  'rg.scope_code': 'This notice only concerns packs with the code {codes} after the barcode, marked {marks}.',
  'rg.scope_start': 'The rings start from that plant only;', 'rg.scope_start_n': 'The rings start from those plants only;',
  'rg.scope_left': '{plants}, which packs the same barcode, is left out as the notice says.',
  'rg.scope_left_n': '{plants}, which pack the same barcode, are left out as the notice says.',
  'rg.and': ' and ',
  'rg.note_1s': 'The notice concerns a plant missing from the graph: the other plants its barcode reaches are left out, as the notice says.',
  'rg.note_3e': 'The group behind the plant or the brand adds no product beyond the inner rings: no other plant or brand of it in the graph.',
  'rg.caution_strong': 'A ring is a list to check, never a list of affected products.',
  'rg.caution_rest': 'Same plant, same ingredient or same group does not mean same line or same batch. Each strength is measured once over all French notices, not for this recall.',
  'rg.v1': 'Strong lead', 'rg.v2': 'Moderate lead', 'rg.v3': 'Context only', 'rg.how': 'How we measure', 'rg.about': 'about {n}',
  'rg.lede_none': 'No other product of the graph around this notice: only the products it lists.',
  'rg.big.one': 'product to check first', 'rg.big.other': 'products to check first',
  'rg.big_ctx.one': 'product in the same group', 'rg.big_ctx.other': 'products in the same group',
  'rg.why_1': 'Made at the same plant as the recalled product.', 'rg.why_2': 'They list the contaminated ingredient the notice names.',
  'rg.why_3': 'Made by the other plants and brands of the same group.',
  'rg.later.one': '{n} of them was recalled later by its own notice.', 'rg.later.other': '{n} of them were recalled later by their own notice.',
  'rg.then': 'Then {list}.', 'rg.then_2': '{n} through the same ingredient (moderate lead)', 'rg.then_3': '{n} in the same group (context only)',
  'go.title': "Go further", 'go.sub': "Filter by date or country, or simulate a recall of this plant.", 'go.how': "How it works", 'casc.next_one': "After a first recall, a plant gets another notice within {w} days about {k} times as often as plants of the same size and country that had recalls before too. A lead, not a prediction.", 'rg.big_sis.one': "sister product", 'rg.big_sis.other': "sister products", 'rg.not_yet.one': "{n} not recalled yet", 'rg.not_yet.other': "{n} not recalled yet", 'rg.not_by.one': "{n} not recalled by {date}", 'rg.not_by.other': "{n} not recalled by {date}", 'rg.none_yet': "None recalled on its own yet", 'rg.gap': "Ring 1 counts {r}: {n} under the oval mark, {m} more under the packer code of the same site.", 'rg.gap_other': "Ring 1 counts {r}: {n} at the plant the notice names, {m} more at plants reached through the recalled product.", 'rg.later90.one': "{n} of them was recalled by its own notice within {d}.", 'rg.later90.other': "{n} of them were recalled by their own notice within {d}.", 'rg.dayone.one': "Whopakit would have put it on the check list on day one.", 'rg.dayone.other': "Whopakit would have put them on the check list on day one.", 'rg.since.one': "{n} of them was also recalled since{later}.", 'rg.since.other': "{n} of them were also recalled since{later}.", 'rg.since_more.one': "{n} more was recalled since{later}.", 'rg.since_more.other': "{n} more were recalled since{later}.", 'rg.later_by': ", {d} later", 'rg.range': "{a} to {b}",
  'sev.label': 'Severity', 'sev.severe': 'Severe', 'sev.serious': 'Serious', 'sev.moderate': 'Moderate', 'sev.low': 'Low', 'sev.none': 'Not graded',
  'sev.why_pathogen': 'Pathogen: {name}', 'sev.why_micro': 'Microbiological risk, no pathogen named', 'sev.why_mould': 'Mould',
  'sev.why_allergen': 'Undeclared allergen', 'sev.why_allergen_n': 'Undeclared allergen: {name}', 'sev.why_foreign_body': 'Foreign body',
  'sev.why_physical': 'Physical risk (injury, faulty pack)', 'sev.why_chemical': 'Chemical or pesticide limit exceeded',
  'sev.why_labelling': 'Labelling error', 'sev.why_other': 'Other hazard',
  'sev.note': 'Indicative, from the hazard type of the official notice.',
  'sev.scale_severe': 'A pathogen named in the notice: Listeria, Salmonella, E. coli STEC, botulism and others.',
  'sev.scale_serious': 'Undeclared allergen, foreign body, physical risk, or a microbiological risk with no dangerous strain named.',
  'sev.scale_moderate': 'A chemical limit exceeded (pesticides, ethylene oxide, mycotoxins) or mould.',
  'sev.scale_low': 'Labelling: a wrong date or a missing mention.',
  'sev.scale_src': 'Whopakit reads the grade from the type of hazard alone. It is not an official grade: the authority weighs each case (dose, lot, who eats the product).',
  'rv.open': 'Enlarge the notice photo', 'rv.photo': 'Notice photo', 'rv.close': 'Close',
  'rg.wi_eyebrow': 'What if?', 'rg.wi_title': 'And if this plant were recalled tomorrow?',
  'rg.wi_sub': 'Whopakit writes a fictitious recall of the plant in a Relate transaction, reads its rings inside it, then rolls the transaction back. The counts before and after show the graph is left as it was.',
  'rg.wi_run': 'Simulate a recall of {plant}', 'rg.wi_ing': 'With the same contaminated ingredient: {name}',
  'rg.wi_busy': 'Transaction running…', 'rg.wi_error': 'This server does not run what-if transactions.',
  'rg.wi_too_common': '{name} is listed by {n} products: too many for a live transaction on this public server (up to {max}). Run it without the ingredient, or {play}.',
  'rg.wi_play': 'in your browser',
  'rg.wi_lead': 'A fictitious recall of {plant} would draw {r1} at the same plant, {r2} through the ingredient and {r3} in the same group.',
  'rg.wi_lead_noing': 'A fictitious recall of {plant} would draw {r1} at the same plant and {r3} in the same group.',
  'rg.wi_before': 'Before', 'rg.wi_inside': 'Inside the transaction', 'rg.wi_after': 'After ROLLBACK',
  'rg.wi_nodes': 'Nodes', 'rg.wi_rels': 'Relationships', 'rg.wi_recalls': 'Recalls',
  'rg.wi_ok': 'Rolled back: same counts as before, {n} fictitious recall left.', 'rg.wi_ko': 'The counts differ after the rollback.',
  'chain.k_Company': 'Company', 'chain.k_Ingredient': 'Ingredient',
  'chain.OPERATED_BY': 'run by', 'chain.PART_OF': 'part of', 'chain.OWNED_BY': 'owned by',
  'chain.CONCERNS_INGREDIENT': 'names the ingredient', 'chain.HAS_INGREDIENT': 'lists it', 'chain.IS_A': 'a kind of'
};
const TR = (k, v) => I.has(k) ? T(k, v) : esc(RG_EN[k] || k).replace(/\{(\w+)\}/g, (m, x) => !v || !(x in v) ? m
  : (v[x] && typeof v[x] === 'object' && '__html' in v[x]) ? v[x].__html : esc(typeof v[x] === 'number' ? fmt(v[x]) : v[x]));
const tx = k => I.has(k) ? t(k) : (RG_EN[k] || k);   /* plain text (attributes set as text) */
/* a plural key (k.one / k.other): the dictionary when it has it, else the English forms of RG_EN */
const TP = (k, v) => I.has(k + '.other') ? T(k, v) : TR(k + (v && v.n === 1 ? '.one' : '.other'), v);
const num2 = x => I.num(Number(x) || 0, {minimumFractionDigits: 2, maximumFractionDigits: 2});
const ringsOn = () => stats().then(c => !!(c && Number(c.Ingredient) > 0)).catch(() => false);
const ringsP = {};
const ringsGet = (id, asof) => { const k = id + '|' + (asof || '');
  return ringsP[k] || (ringsP[k] = api('/api/recall/' + encodeURIComponent(id) + '/rings' + (asof ? '?as_of=' + encodeURIComponent(asof) : '')).catch(e => { delete ringsP[k]; throw e; })); };
let ringsSeq = 0;

/* the target: three bands around the recall, a dot per product up to a cap (log scale), the product count on each band */
function ringsTarget(rings){
  const C = 160, R = [0, 64, 104, 144], W = 30;
  let seed = 7;
  const rnd = () => { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; };
  const band = k => {
    const r = rings[k] || {counts: {products: 0}}, n = r.counts.products || 0;
    const dots = n ? Math.min(90, Math.round(5 + 13 * Math.log10(1 + n))) : 0;
    let d = '';
    for(let i = 0; i < dots; i++){ const a = rnd() * 2 * Math.PI, rr = R[k] + (rnd() - .5) * (W - 10); d += `<circle class="rg-dot" cx="${(C + rr * Math.cos(a)).toFixed(1)}" cy="${(C + rr * Math.sin(a)).toFixed(1)}" r="2.6"/>`; }
    const lab = fmt(n);
    if(!n) return '';   /* fix-rappel: an empty ring is not drawn */
    return `<g class="rg-b rg-k${k}${n ? '' : ' rg-empty'}" data-ring="${k}" tabindex="0" role="button" aria-label="${TR('rg.band_aria', {k, name: tx('rg.name_' + k), n: I.raw(cnt(n, 'products'))})}">
      <circle class="rg-band" cx="${C}" cy="${C}" r="${R[k]}" stroke-width="${W}"/>${d}
      <text class="rg-lab" x="${C}" y="${C - R[k] + 5}" text-anchor="middle">${esc(lab)}</text>
      <text class="rg-idx" x="${C - R[k]}" y="${C + 4.5}" text-anchor="middle">${k}</text></g>`;
  };
  const r0 = (rings[0] && rings[0].counts.products) || 0;
  const outer = [3, 2, 1].find(k => rings[k] && rings[k].counts.products) || 0, ext = outer ? Math.min(160, R[outer] + W / 2 + 16) : 46;
  return `<svg class="rg-svg" viewBox="${C - ext} ${C - ext} ${2 * ext} ${2 * ext}" xmlns="http://www.w3.org/2000/svg">${band(3)}${band(2)}${band(1)}
    <g class="rg-b rg-k0${r0 ? '' : ' rg-empty'}" data-ring="0" tabindex="0" role="button" aria-label="${TR('rg.band_aria', {k: 0, name: tx('rg.name_0'), n: I.raw(cnt(r0, 'products'))})}">
      <circle class="rg-core" cx="${C}" cy="${C}" r="30"/><g transform="translate(${C - 13} ${C - 14}) scale(1.08)" class="rg-ico">${RECALL_PATHS}</g></g></svg>`;
}
/* the drawn width of the target: smaller when the outer rings are empty (they are not drawn) */
const ringsFigW = rings => { const R = [0, 64, 104, 144], outer = [3, 2, 1].find(k => rings[k] && rings[k].counts.products) || 0;
  return Math.round(240 * Math.sqrt((outer ? Math.min(160, R[outer] + 31) : 46) / 160)); };
/* the strength of a ring, as a verdict: three bars (strong 3, moderate 2, context 0) and a word; the measured figure
   is in the ring's detail, the method behind "How we measure" */
function ringForce(k){
  if(!k) return `<span class="rg-f f0">${TR('rg.f0')}</span>`;
  const f = RING_FORCE[k], bars = [0, 1, 2].map(i => `<i class="${i < f.level ? 'on' : ''}"></i>`).join('');
  return `<span class="rg-f f${k}"><span class="rg-bars" aria-hidden="true">${bars}</span>${TR('rg.v' + k)}</span>`;
}
/* the measured figure of a ring, one line, its asterisk opens "How we measure" */
const ringMeasure = k => { const f = RING_FORCE[k]; if(!f) return '';
  const words = k === 1 ? TR('rg.f1', {x: Math.round(f.x)}) : k === 2 ? TR('rg.f2', {x: num1(f.ep)}) : TR('rg.f' + k);
  return `<p class="rg-meas">${words}<button type="button" class="rg-ast" data-how aria-label="${esc(tx('rg.how'))}">*</button></p>`; };
/* the example path, hop by hop, with the direction of each relationship (PART_OF goes up to the group, then down) */
const RP_DIR = {AT_PLANT: 'Recall', RECALLS: 'Recall', MADE_AT: 'Product', HAS_BRAND: 'Product', IN_FAMILY: 'Brand', OPERATED_BY: 'Plant',
  OWNED_BY: 'BrandFamily', CONCERNS_INGREDIENT: 'Recall', HAS_INGREDIENT: 'Product'};
function ringPath(r, ing){
  const p = r.example_path;
  if(!p || !Array.isArray(p.nodes) || !Array.isArray(p.rels) || p.rels.length !== p.nodes.length - 1) return '';
  const gids = algList(r.groups).map(g => g.id), gi = (p.keys || []).findIndex(k => gids.includes(k));
  const node = (i) => {
    const kind = p.labels[i], key = (p.keys || [])[i], nm = p.nodes[i];
    const grp = kind === 'Company' && i === gi;
    let big = cap(nm || key), small = '', href = '';
    if(kind === 'Plant'){ big = plantShort(key, nm); small = codeTxt(key); href = '#/plant/' + encodeURIComponent(key); }
    else if(kind === 'Company') big = niceName(nm || key);
    else if(kind === 'Ingredient') big = cap(ing[key] || nm || key);
    else if(kind === 'Product'){ href = '#/product/' + encodeURIComponent(key); }
    else if(kind === 'Recall'){ big = cap(String(nm || '').slice(0, 70)) + (String(nm || '').length > 70 ? '…' : ''); small = key; }
    const tag = href ? 'a' : 'span';
    return `<${tag} class="ch-n k-${esc(String(kind).toLowerCase())}${grp ? ' k-group' : ''}"${href ? ` href="${href}"` : ''}><small>${grp ? TR('rg.k_group') : TR('chain.k_' + kind)}</small><b>${esc(big)}</b>${small ? `<i>${esc(small)}</i>` : ''}</${tag}>`;
  };
  const edge = i => { const rt = p.rels[i], a = p.labels[i];
    const fwd = rt === 'PART_OF' ? (gi < 0 || i < gi) : rt === 'IS_A' ? false : RP_DIR[rt] === a;
    return `<span class="ch-e"><span class="mono">${fwd ? '' : '←'}${esc(rt)}${fwd ? '→' : ''}</span><small>${TR('chain.' + rt)}</small></span>`; };
  return `<div class="rg-path"><div class="h3">${T('chain.eyebrow', {n: p.rels.length})}</div>
    <div class="ch-row">${p.nodes.map((x, i) => (i ? edge(i - 1) : '') + node(i)).join('')}</div></div>`;
}
/* the Cypher of one ring: its slice of the query log, long code lists cut so the terminal stays readable */
const cutParams = o => { const out = {}; Object.entries(o || {}).forEach(([k, v]) => { out[k] = Array.isArray(v) && v.length > 6 ? v.slice(0, 5).concat([`… +${fmt(v.length - 5)}`]) : v; }); return out; };
function ringQueries(j){
  const rings = j.data.rings, log = algList(j.queries), total = rings.reduce((a, r) => a + algList(r.cypher).length, 0);
  let at = log.length - total;
  return rings.map(r => {
    const cs = algList(r.cypher), qs = log.slice(Math.max(0, at), at + cs.length);
    at += cs.length;
    const same = qs.length === cs.length && qs.every((q, i) => String(q.cypher || '').trim() === String(cs[i]).trim());
    const list = same ? qs.map(q => Object.assign({}, q, {params: cutParams(q.params)})) : cs.map(c => ({cypher: c, params: {}, ms: 0, rows: 0}));
    list.matched = same;
    return list;
  });
}
const RG_NOTE = r => { const s = String(r.note || '');
  if(r.ring === 0) return r.counts.products ? '' : TR('rg.note_0');
  if(!s) return '';
  if(r.ring === 1) return algList(r.plants_left_out).length ? TR('rg.note_1s') : TR('rg.note_1');
  if(r.ring === 2) return /allergen/i.test(s) ? TR('rg.note_2a') : TR('rg.note_2');
  if(r.ring === 3) return algList(r.groups).length ? TR('rg.note_3e') : TR('rg.note_3');
  return esc(s); };
/* one ring = one line: its number, its name, its key figure and its verdict; the detail opens on a click */
function ringCard(r, qs, ctx){
  const k = r.ring, c = r.counts, own = r.own_recalls || {};
  if(!c.products) return '';   /* fix-rappel: an empty ring is not shown */
  const counts = ['plants', 'brands'].map(x => `<span><b>${fmt(c[x])}</b> ${lbl(c[x], x)}</span>`).join('');
  const ownTxt = !c.products || !k ? '' : (own.before || own.later)
    ? TR(ctx.asof ? 'rg.own_asof' : 'rg.own', {before: own.before || 0, later: own.later || 0, date: I.date(ctx.asof)}) : TR('rg.own_none');
  let via = '';
  if(k === 1 && algList(r.plants_named).length){
    const seen = new Set(), pl = r.plants_named.filter(cd => { const s = ovSite(cd); if(seen.has(s)) return false; seen.add(s); return true; });
    via = pl.map(cd => `<a class="rg-chip" href="#/plant/${encodeURIComponent(cd)}">${picon('xs')}${esc(plantShort(cd))} <span class="mono">${esc(codeTxt(cd))}</span></a>`).join(' ');
  }
  if(k === 2) via = algList(r.ingredients_named).filter(x => x.agent !== 'undeclared_allergen').map(x => `<span class="rg-chip">${esc(cap(ctx.ing[x.id] || x.name || x.id))}</span>`).join(' ');
  if(k === 3) via = algList(r.groups).map(g => `<span class="rg-chip">${esc(niceName(g.name))} <small>${g.via === 'owner of the recalled brand' ? TR('rg.via_owner') : TR('rg.via_operator')}</small></span>`).join(' ');
  const ex = algList(r.examples).slice(0, 8), ST = {'recalled before': 'before', 'recalled later': 'later'};
  const exl = ex.length ? `<div class="rg-ex"><div class="h3">${TR('rg.ex', {n: ex.length, total: c.products})}</div><div class="rg-exl">${ex.map(e => {
    const st = ST[e.status] || 'check';
    return `<a class="rg-exi" href="#/product/${encodeURIComponent(e.code)}">${pimg(e.image)}<span class="t">${esc(cap(e.name || e.code))}<small>${esc(algList(e.brands).slice(0, 2).join(', '))}</small></span><span class="rg-st ${st}">${TR('rg.st_' + st)}</span></a>`; }).join('')}</div></div>` : '';
  const note = RG_NOTE(r);
  return `<li class="rg-row rg-k${k}${c.products ? '' : ' rg-empty'}" id="rg-card-${k}" data-q="${qs && qs.matched ? 1 : 0}">
    <details class="rg-card"><summary class="rg-h"><span class="rg-n">${k}</span><span class="rg-tt"><b>${TR('rg.name_' + k)}</b></span>
      <span class="rg-key"><b>${fmt(c.products)}</b> ${lbl(c.products, 'products')}</span>${c.products || !k ? ringForce(k) : '<span class="rg-f rg-f-no"></span>'}<span class="rg-chev" aria-hidden="true"></span></summary>
    <div class="rg-body">
      <p class="rg-rule">${TR('rg.rule_' + k)}</p>
      ${c.products ? `<div class="rg-c">${counts}</div>` : ''}
      ${ownTxt ? `<p class="rg-own">${ownTxt}</p>` : ''}
      ${note ? `<p class="rg-note">${note}</p>` : ''}
      ${via ? `<div class="rg-via"><span class="rg-vl">${TR('rg.through')}</span>${via}</div>` : ''}
      ${ringMeasure(k)}
      ${ringPath(r, ctx.ing)}
      ${exl}
      ${terminal(qs)}
    </div></details>
  </li>`;
}
/* a notice limited to one plant (API field scope): the rings start from the plant it concerns, the plants of the same
   barcode it leaves out (and that the barcode reaches in the graph) are named, as the notice says */
const scopeLeft = s => algList(s && s.excluded).filter(x => x.reached && x.code);
function scopeNote(s){
  const marks = algList(s && s.concerned_marks), codes = algList(s && s.codes_after_barcode), site = new Map();
  /* one entry per site (an approved plant and the packer code of the same commune are one site), the named one first */
  scopeLeft(s).forEach(x => { const k = ovSite(x.code), o = site.get(k); if(!o || (!plantOf(o.code, o.name).name && plantOf(x.code, x.name).name)) site.set(k, x); });
  const left = [...site.values()];
  if(!left.length || !marks.length) return '';
  const pl = left.map(x => { const nm = plantOf(x.code, x.name).name;
    return nm ? `<b>${esc(nm)}</b> (<span class="mono">${esc(markTxt(x.code))}</span>)` : `<b class="mono">${esc(markTxt(x.code))}</b>`; });
  const list = pl.length > 1 ? pl.slice(0, -1).join(', ') + TR('rg.and') + pl[pl.length - 1] : pl[0];
  const head = s.kind === 'code_after_barcode' && codes.length ? TR('rg.scope_code', {codes: I.raw(codeList(codes)), marks: I.raw(markList(marks))})
    : TR('rg.scope_marks', {marks: I.raw(markList(marks))});
  return `${head} ${TR(marks.length > 1 ? 'rg.scope_start_n' : 'rg.scope_start')} ${TR(left.length > 1 ? 'rg.scope_left_n' : 'rg.scope_left', {plants: I.raw(list)})}`;
}
/* the answer first, in one look: the products to check first (the nearest ring that holds products), how strong that
   lead is, then the other rings in one line, and the warning. Round figures from a thousand up, exact in the rings */
const rgRound = n => n < 1000 ? fmt(n) : TR('rg.about', {n: Math.round(n / (n < 10000 ? 100 : 1000)) * (n < 10000 ? 100 : 1000)});
/* fix-rappel (11/12): when the nearest ring is the plant and the recall answer is there, the big figure is the list's
   own count of sister products (sibling_totals), so the big figure, the plant line, the list and the graph say the same
   number; a short line says why ring 1 counts more (the packer code of the same site). "Recalled later" is split at
   90 days, the window of the backtest: only a sister recalled within 90 days earns "on the check list on day one" */
const daysTxt = (a, b) => a === b ? cnt(b, 'days') : TR('rg.range', {a, b: I.raw(cnt(b, 'days'))});
/* ring 1 counts more than the list when it also follows the packer code of the same site (recall 4157:
   247 = 201 under the oval mark + 46 under EMB 72331A). Readers took "201" next to "247" for an inconsistency, so
   when the gap is the same site the big figure, the plant line and the list header take ring 1's figure, and the
   201 is named for what it is: the products under the oval mark. site false = plants reached through a recalled product */
function siteGap(rings, S){
  if(!S || S.total == null || S.country) return null;
  const r1 = rings.find(r => r.ring === 1), n1 = ((r1 || {}).counts || {}).products || 0;
  if(n1 <= S.total) return null;
  const extra = algList(r1.plants_named).filter(cd => !S.plants.includes(cd));
  const site = !!(extra.length && extra.every(cd => S.plants.some(p => ovSite(p) === ovSite(cd))));
  return {site, r: n1, n: S.total, m: n1 - S.total, own: r1.own_recalls || {}};
}
function ringsLede(rings, sis){
  const byK = k => rings.find(r => r.ring === k), n = k => ((byK(k) || {}).counts || {}).products || 0;
  const first = [1, 2, 3].find(k => n(k) > 0);
  const warn = `<p class="rg-na"><b>${T('caution.recall_strong')}</b> ${TR('rg.caution_strong')}</p>`;
  if(!first) return `<div class="rg-lede"><p class="rg-why">${TR('rg.lede_none')}</p>${warn}</div>`;
  const then = [1, 2, 3].filter(k => k > first && n(k) > 0).map(k => TR('rg.then_' + k, {n: I.raw(`<b>${rgRound(n(k))}</b>`)}));
  const list = then.length > 1 ? then.slice(0, -1).join(', ') + TR('rg.and') + then[then.length - 1] : then[0];
  const S = first === 1 && sis && sis.total != null ? sis : null;
  const G = S ? siteGap(rings, S) : null, onSite = !!(G && G.site);
  const big = S ? (onSite ? G.r : S.total) : n(first);
  let sub = '', gap = '', lat = '';
  if(S){
    /* on the same site, "not recalled yet" counts ring 1: its products minus those with their own recall (never fewer than the list says) */
    const tot = onSite ? G.r : S.total, rec = onSite ? Math.max((G.own.before || 0) + (G.own.later || 0), S.total - S.check) : S.total - S.check, chk = tot - rec;
    sub = chk >= tot ? TR('rg.none_yet') : TP(S.asof ? 'rg.not_by' : 'rg.not_yet', {n: chk, date: I.date(S.asof)});
    /* ring 1 also follows the packer code of the same site (or the plant of a recalled product): say where the gap comes from */
    if(G) gap = TR(G.site ? 'rg.gap' : 'rg.gap_other', {r: G.r, n: G.n, m: G.m});
    const later = x => x != null ? TR('rg.later_by', {d: I.raw(x)}) : '';
    if(S.within) lat += `<p class="rg-later">${TP('rg.later90', {n: S.within, d: I.raw(cnt(S.wmax, 'days'))})} <span>${TP('rg.dayone', {n: S.within})}</span></p>`;
    if(S.rest) lat += `<p class="rg-since">${TP(S.within ? 'rg.since_more' : 'rg.since', {n: S.rest, later: I.raw(later(S.rknown === S.rest ? daysTxt(S.rmin, S.rmax) : null))})}</p>`;
  } else {
    /* no list to read the days from: a neutral line, never "day one" */
    const l = ((byK(first) || {}).own_recalls || {}).later || 0;
    if(l) lat = `<p class="rg-since">${TP('rg.since', {n: l, later: ''})}</p>`;
  }
  return `<div class="rg-lede rg-k${first}">
    <p class="rg-big"><b data-count="${big}">${fmt(big)}</b><span>${S ? TP('rg.big_sis', {n: big}) : TP(first === 3 ? 'rg.big_ctx' : 'rg.big', {n: big})}</span></p>
    ${sub ? `<p class="rg-sub">${sub}</p>` : ''}
    ${gap && onSite ? `<p class="rg-gap rg-gap-top">${gap}</p>` : ''}
    <p class="rg-why">${TR('rg.why_' + first)} ${ringForce(first)}</p>
    ${gap && !onSite ? `<p class="rg-gap">${gap}</p>` : ''}
    ${lat}
    ${then.length ? `<p class="rg-then">${TR('rg.then', {list: I.raw(list)})}</p>` : ''}
    ${warn}
  </div>`;
}
/* the recall answer arrived (or changed with a filter) after the rings: redraw the lede with the list's figures */
/* the plant line of the header and the list header follow the big figure when ring 1 is the same site */
function siteGapSync(id){
  const L = ringsLast[id], S = recallSis[id], G = L && S ? siteGap(L.rings, S) : null, on = !!(G && G.site);
  const h = document.querySelector('[data-sisn]'), l = document.querySelector('[data-sisl]');
  if(h){ if(h.dataset.orig == null) h.dataset.orig = h.innerHTML; h.innerHTML = on ? cnt(G.r, 'sisters') : h.dataset.orig; }
  if(l){ if(l.dataset.orig == null) l.dataset.orig = l.innerHTML;
    const oval = on ? T('recall.list_oval', {n: G.n}) : '';
    l.innerHTML = !on ? l.dataset.orig : S.shown < S.total ? T('recall.list_count', {sisters: I.raw(oval), n: S.shown}) : oval; }
}
function ringsLedeSync(id){
  siteGapSync(id);
  const L = ringsLast[id], el = document.querySelector('#rings .rg-lede');
  if(!L || !el) return;
  const k = JSON.stringify(recallSis[id] || null);
  if(el.dataset.sis === k) return;
  el.outerHTML = ringsLede(L.rings, recallSis[id]);
  const nl = document.querySelector('#rings .rg-lede');
  if(nl){ nl.dataset.sis = k; countUp(nl); }
}
/* every method sentence in one place, behind the asterisks */
function ringsHow(){
  const sub = k => { const f = RING_FORCE[k], v = {}; ['x', 'lo', 'hi', 'raw', 'ep', 'eplo', 'ephi', 'oh'].forEach(n => { if(f[n] != null) v[n] = num2(f[n]); }); return TR('rg.f' + k + '_sub', v); };
  return `<details class="rg-how" id="rg-how"><summary><span class="rg-ast" aria-hidden="true">*</span>${TR('rg.how')}</summary>
    <div class="rg-how-b"><p>${TR('rg.lead')}</p><p>${TR('rg.fig_cap')}</p>
      ${[1, 2, 3].map(k => `<p class="rg-k${k}"><b>${TR('rg.name_' + k)}.</b> ${sub(k)}</p>`).join('')}
      <p>${TR('rg.caution_rest')}</p></div></details>`;
}
function ringsMain(j, ctx){
  const d = j.data, rings = algList(d.rings).slice().sort((a, b) => a.ring - b.ring), qs = ringQueries({data: {rings}, queries: j.queries});
  const sn = d.scope ? scopeNote(d.scope) : '';
  if(ctx.id != null) ringsLast[ctx.id] = {rings};
  return `<div class="shead rg-head"><div><div class="eyebrow"><i data-eb="rg.eyebrow"></i>${TR('rg.eyebrow')}</div><h2>${TR('rg.title')}</h2></div></div>
    ${ringsLede(rings, recallSis[ctx.id])}
    <div class="rg-ovs" id="rg-ovs"${sn ? ` data-src="api">${ICON_INFO}<p>${sn}</p>` : ' hidden>'}</div>
    <div class="rg-grid">
      <figure class="rg-fig" style="--rgw:${ringsFigW(rings)}px">${ringsTarget(rings)}</figure>
      <ol class="rg-list">${rings.map((r, i) => ringCard(r, qs[i], ctx)).join('')}</ol>
    </div>
    ${ringsHow()}`;
}
/* "what if": one button per plant the notice names; the same contaminated ingredient as an option */
function whatifCard(plants, ing){
  return `<section class="card rg-wi" id="rg-wi">
    <div class="eyebrow"><i data-eb="rg.wi_eyebrow"></i>${TR('rg.wi_eyebrow')}</div>
    <h3 class="rg-wi-t">${TR('rg.wi_title')}</h3>
    ${astNote(TR('rg.wi_sub'))}
    ${ing ? `<label class="rg-wi-ing"><input type="checkbox" id="rg-wi-ing" value="${esc(ing.id)}" data-name="${esc(ing.name)}"> <span>${TR('rg.wi_ing', {name: ing.name})}</span></label>` : ''}
    <div class="rg-wi-btns">${plants.map(p => `<button type="button" class="btn sm" data-wi="${esc(p.code)}">${picon('xs')}<span>${TR('rg.wi_run', {plant: plantShort(p.code, p.name)})}</span></button>`).join('')}</div>
    <div class="rg-wi-out" aria-live="polite"></div>
  </section>`;
}
function whatifResult(j){
  const d = j.data, w = d.whatif || {}, pr = d.proof || {}, rings = algList(w.rings);
  const byK = k => (rings.find(r => r.ring === k) || {counts: {products: 0}}).counts;
  const one = k => cnt(byK(k).products, 'products');
  const pl = plantShort(d.plant, d.plant_name), ks = d.ingredient ? [1, 2, 3] : [1, 3];
  const lead = d.ingredient ? TR('rg.wi_lead', {plant: pl, r1: I.raw(one(1)), r2: I.raw(one(2)), r3: I.raw(one(3))})
                            : TR('rg.wi_lead_noing', {plant: pl, r1: I.raw(one(1)), r3: I.raw(one(3))});
  const row = (lab, o, cls) => `<tr class="${cls}"><th scope="row">${lab}</th><td>${fmt(o && o.nodes)}</td><td>${fmt(o && o.relationships)}</td><td>${fmt(o && o.recalls)}</td></tr>`;
  const ok = pr.identical && pr.fictitious_recall_left === 0;
  const mini = ks.map(k => `<span class="rg-mini rg-k${k}"><i>${k}</i><b>${fmt(byK(k).products)}</b> ${lbl(byK(k).products, 'products')}</span>`).join('');
  const qs = algList(j.queries).map(q => Object.assign({}, q, {params: cutParams(q.params)}));
  return `<p class="rg-wi-lead">${lead}</p><div class="rg-minis">${mini}</div>
    <div class="rg-proof-w"><table class="rg-proof"><thead><tr><th></th><th scope="col">${TR('rg.wi_nodes')}</th><th scope="col">${TR('rg.wi_rels')}</th><th scope="col">${TR('rg.wi_recalls')}</th></tr></thead>
      <tbody>${row(TR('rg.wi_before'), pr.before, '')}${row(TR('rg.wi_inside'), pr.inside_transaction, 'in')}${row(TR('rg.wi_after'), pr.after_rollback, ok ? 'ok' : 'ko')}</tbody></table></div>
    <p class="rg-wi-v ${ok ? 'ok' : 'ko'}">${ok ? ICON_CHECK : ''}${ok ? TR('rg.wi_ok', {n: pr.fictitious_recall_left || 0}) : TR('rg.wi_ko')}</p>
    ${terminal(qs)}`;
}
/* the section: shown only on an API with the v10 layers, refreshed when the "as of" filter changes */
async function ringsShow(id, d, f){
  const box = document.getElementById('rings');
  if(!box) return;
  const seq = ++ringsSeq;
  if(!(await ringsOn())){ box.hidden = true; return; }
  if(seq !== ringsSeq) return;
  const main = box.querySelector('.rg-main');
  if(main) main.classList.add('busy');
  let j = null;
  try{ j = await ringsGet(id, f.asof); }catch(e){ j = null; }
  if(seq !== ringsSeq || !document.body.contains(box)) return;
  if(!j || !j.data || !Array.isArray(j.data.rings) || !j.data.rings.some(r => r.counts && r.counts.products)){ box.hidden = true; return; }
  /* ingredient names in the active language when the recall answer has them (name_fr) */
  const ing = {};
  algList(d.ingredients).forEach(x => { if(x.id) ing[x.id] = (I.lang() === 'fr' && x.name_fr) || x.name; });
  let m = main;
  if(!m){ box.innerHTML = '<div class="rg-main"></div>'; m = box.querySelector('.rg-main'); }
  /* the open rings, their open Cypher and "How we measure" stay open when the "as of" filter redraws the section */
  const keep = [...m.querySelectorAll('details[open]')].map(x => x.id || [(x.closest('.rg-row') || {}).id, x.classList.contains('term') ? 'term' : 'rg-card']);
  box.hidden = false;
  m.innerHTML = ringsMain(j, {asof: f.asof, ing, id});
  m.classList.remove('busy'); box.classList.remove('rg-wait');
  const lede = m.querySelector('.rg-lede');
  if(lede) lede.dataset.sis = JSON.stringify(recallSis[id] || null);
  countUp(lede);
  siteGapSync(id);
  keep.forEach(k => { const dt = typeof k === 'string' ? document.getElementById(k) : (k[0] && document.getElementById(k[0]) || {querySelector(){ return null; }}).querySelector('details.' + k[1]); if(dt) dt.open = true; });
  /* a band of the target opens its ring */
  box.querySelectorAll('.rg-b').forEach(g => {
    const go = () => { const c = document.getElementById('rg-card-' + g.dataset.ring); if(!c) return; const dt = c.querySelector('details.rg-card'); if(dt) dt.open = true;
      c.scrollIntoView({behavior: REDUCED ? 'auto' : 'smooth', block: 'start'}); c.classList.remove('flash'); void c.offsetWidth; c.classList.add('flash'); };
    g.addEventListener('click', go);
    g.addEventListener('keydown', e => { if(e.key === 'Enter' || e.key === ' '){ e.preventDefault(); go(); } });
  });
  /* the asterisks open "How we measure" */
  box.querySelectorAll('[data-how]').forEach(b => b.addEventListener('click', e => { e.preventDefault(); e.stopPropagation(); const h = document.getElementById('rg-how'); if(!h) return; h.open = true; h.scrollIntoView({behavior: REDUCED ? 'auto' : 'smooth', block: 'nearest'}); }));
  /* an API without the field scope (v10 before the scope fix): its rings follow the barcode to every plant, the static
     file says which plant the notice leaves out */
  if(!('scope' in j.data)) ovsLoad().then(o => {
    const n = o && o.notices && o.notices[String(id)], el = document.getElementById('rg-ovs');
    if(!el || seq !== ringsSeq || !n || n.scope_kind !== 'oval' || !algList(n.concerned_marks).length) return;
    const ok = new Set(n.concerned_marks.map(ovSite)), r1 = j.data.rings.find(r => r.ring === 1) || {}, seen = new Set();
    const out = algList(r1.plants_named).filter(cd => { const s = ovSite(cd); if(ok.has(s) || seen.has(s)) return false; seen.add(s); return true; });
    if(!out.length) return;
    el.innerHTML = `${ICON_INFO}<p>${TR('rg.ovs_note', {marks: I.raw(markList(n.concerned_marks)), plants: I.raw(out.map(cd => `<b>${esc(plantShort(cd))}</b> <span class="mono">${esc(markTxt(cd))}</span>`).join(TO('ovs.or')))})}</p>`;
    el.hidden = false;
  });
  /* "what if": once per page, it does not follow the filters; it sits in "Go further" */
  const wib = document.querySelector('#gofar .rg-wib');
  if(wib && !wib.firstElementChild){
    const out = new Set(scopeLeft(j.data.scope).map(x => x.code));
    const plants = algList(d.plants).filter(p => p.code && !out.has(p.code)).slice(0, 3);
    if(!plants.length) return;
    const r2 = j.data.rings.find(r => r.ring === 2) || {};
    /* the ingredient of the example path first (the most specific one the notice names), else the first contaminant */
    const named = algList(r2.ingredients_named).filter(x => x.agent !== 'undeclared_allergen' && x.id), pk = ((r2.example_path || {}).keys || [])[1];
    const i0 = named.find(x => x.id === pk) || named[0];
    wib.innerHTML = whatifCard(plants, i0 ? {id: i0.id, name: cap(ing[i0.id] || i0.name || i0.id)} : null);
  }
  if(wib) wireWhatif(wib);
}
function wireWhatif(box){
  const card = box.querySelector('#rg-wi');
  if(!card || card.dataset.wired) return;
  card.dataset.wired = '1';
  const out = card.querySelector('.rg-wi-out'), btns = [...card.querySelectorAll('[data-wi]')], ingEl = card.querySelector('#rg-wi-ing');
  let wseq = 0;
  btns.forEach(b => b.addEventListener('click', async () => {
    const seq = ++wseq, code = b.dataset.wi, ing = ingEl && ingEl.checked ? ingEl.value : '';
    btns.forEach(x => { x.disabled = true; x.classList.toggle('on', x === b); });
    out.innerHTML = `<p class="rg-wi-busy">${TR('rg.wi_busy')}</p>`;
    let j = null, big = null;
    try{
      /* 422 = the public API refuses an ingredient listed by too many products (one transaction holds its connection) */
      const r = await fetch('/api/whatif/plant/' + encodeURIComponent(code) + (ing ? '?ingredient=' + encodeURIComponent(ing) : ''));
      if(r.status === 422){ const e = await r.json().catch(() => null); big = e && e.detail && e.detail.error === 'ingredient_too_common' ? e.detail : null; }
      else if(r.ok) j = notePlants(await r.json());
    }catch(e){ j = null; }
    if(seq !== wseq || !document.body.contains(card)) return;
    btns.forEach(x => { x.disabled = false; });
    const play = I.raw(`<a href="/static/play/index.html#feat=whatif">${TR('rg.wi_play')}</a>`);
    out.innerHTML = j && j.data && j.data.proof ? whatifResult(j)
      : big ? `<p class="rg-note">${TR('rg.wi_too_common', {name: (ingEl && ingEl.dataset.name) || big.ingredient || '', n: Number(big.products) || 0, max: Number(big.max_products) || 0, play})}</p>`
      : `<p class="rg-note">${TR('rg.wi_error')}</p>`;
  }));
}

/* ---------- the top of a recall page (rappel lot, 11/12): how serious, which brand, which plant, how it was linked ----------
   How serious, at a glance: an indicative grade read from the hazard type the official notice gives (r.hazard, with
   r.pathogen and r.allergen). Severe: a pathogen named (Listeria, Salmonella, E. coli STEC, botulism...). Serious:
   undeclared allergen, foreign body, physical risk, or a microbiological risk with no dangerous strain named. Moderate:
   chemical (pesticides, ethylene oxide, mycotoxins...) or mould. Low: labelling. Other: not graded. Whopakit's reading,
   never an official grade. On a sample of 600 notices: about 44% severe, 24% serious, 26% moderate, 4% low. */
const SEV = ['low', 'moderate', 'serious', 'severe'];
const STEC_RE = /stec|vtec|ehec|shiga|o157|o26\b|o103|o111|o145|ent[ée]ro.?h[ée]morragi|\bshu\b|\bhus\b/i;
const PATHO = {listeria: 'Listeria', salmonella: 'Salmonella', e_coli: 'E. coli', clostridium: 'Clostridium (botulism)', norovirus: 'Norovirus',
  bacillus_cereus: 'Bacillus cereus', staphylococcus: 'Staphylococcus', vibrio: 'Vibrio', campylobacter: 'Campylobacter', cronobacter: 'Cronobacter',
  yersinia: 'Yersinia', brucella: 'Brucella', shigella: 'Shigella', anisakis: 'Anisakis', toxoplasma: 'Toxoplasma'};
const pathoName = p => I.has('sev.p_' + p) ? t('sev.p_' + p) : I.has('hz.' + p) ? t('hz.' + p) : (PATHO[p] || cap(String(p).replace(/_/g, ' ')));
function sevOf(r){
  const h = String(r.hazard || ''), p = String(r.pathogen || '');
  if(h === 'microbiological'){
    if(p === 'mould') return {lv: 'moderate', why: 'mould'};
    if(p === 'e_coli') return STEC_RE.test([r.risk, r.reason, r.title].join(' ')) ? {lv: 'severe', why: 'pathogen', name: 'E. coli STEC'} : {lv: 'serious', why: 'pathogen', name: 'E. coli'};
    return p ? {lv: 'severe', why: 'pathogen', name: pathoName(p)} : {lv: 'serious', why: 'micro'};
  }
  if(h === 'allergen'){ const a = String(r.allergen || '').split(',').filter(Boolean).map(x => I.has('alg.' + x) ? t('alg.' + x) : x);
    return {lv: 'serious', why: a.length ? 'allergen_n' : 'allergen', name: a.join(', ')}; }
  const M = {foreign_body: 'serious', physical: 'serious', chemical: 'moderate', labelling: 'low'};
  return M[h] ? {lv: M[h], why: h} : {lv: 'none', why: 'other'};
}
/* the grade: four steps, the word, what the notice names; the asterisk (the whole line) opens the scale */
function sevBlock(r){
  const s = sevOf(r), n = SEV.indexOf(s.lv) + 1;
  const meter = on => `<span class="sev-m" aria-hidden="true">${SEV.map((x, i) => `<i class="${i < on ? 'on' : ''}"></i>`).join('')}</span>`;
  return `<details class="sev sev-${s.lv}"><summary><span class="sev-k">${TR('sev.label')}</span>${meter(n)}<b class="sev-l">${TR('sev.' + s.lv)}<sup class="sev-a">*</sup></b><span class="sev-w">${TR('sev.why_' + s.why, {name: s.name || ''})}</span></summary>
    <div class="sev-note"><p class="sev-src"><b>*</b> ${TR('sev.note')}</p>
      <ul>${SEV.slice().reverse().map((x, i) => `<li class="sev-${x}${x === s.lv ? ' on' : ''}">${meter(4 - i)}<span><b>${TR('sev.' + x)}.</b> ${TR('sev.scale_' + x)}</span></li>`).join('')}</ul>
      <p>${TR('sev.scale_src')}</p></div></details>`;
}
/* the brand the notice names: its logo when Whopakit has one (assets/logos), the name always */
const rhBrand = f => { const u = logoUrl(f.name);
  return `<a class="rh-brand${u ? ' has-logo' : ''}" href="${brandHref(f.key)}" title="${T('bp.open', {name: f.name})}">${u ? `<span class="rh-blogo"><img src="${esc(u)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.closest('.rh-brand').classList.remove('has-logo');this.parentNode.remove()"></span>` : ''}<span class="rh-bname">${esc(f.name)}</span></a>`; };
/* how the notice reaches the graph: flat labels, the barcode with its bars, the health mark in its oval */
function rhLinks(link){
  const s = String(link || ''), out = [];
  const one = (c, k, pre) => `<span class="rl rl-${c}" title="${T(k + '_t')}">${pre || ''}<span>${T(k)}</span></span>`;
  if(/barcode/.test(s)) out.push(one('bc', 'link.barcode', '<i class="rl-bars" aria-hidden="true"></i>'));
  if(/health_mark/.test(s)) out.push(one('hm', 'link.health_mark'));
  if(s === 'brand_name') out.push(one('bn', 'link.brand_name'));
  if(s === 'likely_product') out.push(one('lp', 'link.likely_product'));
  if(/photo/.test(s)) out.push(one('ph', 'link.photo'));
  return out.join('');
}
/* the notice photo, whole, on a dark screen: a click or Escape closes it */
function photoViewer(src){
  const back = document.activeElement, box = document.createElement('div');
  box.className = 'rv-lb'; box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true'); box.setAttribute('aria-label', tx('rv.photo'));
  box.innerHTML = `<img src="${esc(src)}" alt=""><button type="button" class="rv-x" aria-label="${esc(tx('rv.close'))}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg></button>`;
  const close = () => { box.remove(); document.removeEventListener('keydown', key, true); window.removeEventListener('hashchange', close); document.documentElement.classList.remove('rv-lock'); if(back && back.focus && document.body.contains(back)) back.focus({preventScroll: true}); };
  const key = e => { if(e.key === 'Escape'){ e.preventDefault(); close(); } else if(e.key === 'Tab'){ e.preventDefault(); box.querySelector('.rv-x').focus(); } };
  box.addEventListener('click', close);
  document.addEventListener('keydown', key, true);
  window.addEventListener('hashchange', close);
  document.documentElement.classList.add('rv-lock');
  document.body.appendChild(box);
  box.querySelector('.rv-x').focus({preventScroll: true});
}
function wireHeroPhoto(){
  const ph = view.querySelector('.rhero .ph-wrap[data-zoom]');
  if(!ph) return;
  const go = () => { const img = ph.querySelector('img'); if(img && img.naturalWidth) photoViewer(img.currentSrc || img.src); };
  ph.addEventListener('click', e => { if(e.target.closest('a')) return; go(); });
  ph.addEventListener('keydown', e => { if(e.key === 'Enter' || e.key === ' '){ e.preventDefault(); go(); } });
}
/* reason and risk: the risk line only when it says more than the reason */
const sameTxt = (a, b) => { const x = norm(a), y = norm(b); return !y || x === y || x.includes(y); };

async function viewRecall(id, qs){
  setTab('recalls');
  loading(t('recall.loading'));
  const ringsP0 = ringsOn();   /* in parallel: does this API draw the rings (store v10)? */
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
  const rOn = await ringsP0;
  const nl = esc(noticeLang(r)), linked = graphLink(r), fams = algList(d.names_brands).filter(x => x.key);
  const zoom = !!imgShown(r.image);
  /* one plant: its line counts the sister products, the same number as the rings, the list and the graph */
  const sisOne = d.plants.length === 1 && d.sibling_totals && typeof d.sibling_totals.total === 'number';
  view.innerHTML = wrap(`<a class="back" href="#/recalls">← ${T('recall.back')}</a>
    <article class="card rhero">
      <div class="ph-wrap"${zoom ? ` data-zoom role="button" tabindex="0" aria-label="${esc(tx('rv.open'))}"` : ''}>${pimg(r.image)}${imgCredit(r.image, r.authority, r.url)}<span class="tag">${T('recall.tag')}</span>${zoom ? '<span class="rv-hint" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7"/></svg></span>' : ''}</div>
      <div class="body">
        <div class="eyebrow rh-eb" title="${esc(r.authority || '')}">${noticeLine(r)}</div>
        <h1>${ntitle(r)}</h1>
        ${sevBlock(r)}
        <dl class="facts rh-facts">
          <dt>${T('recall.reason')}</dt><dd lang="${nl}">${esc(cap(r.reason))}</dd>
          ${r.risk && !sameTxt(r.reason, r.risk) ? `<dt>${T('recall.risk')}</dt><dd lang="${nl}">${esc(cap(r.risk))}</dd>` : ''}
          ${fams.length ? `<dt>${T('recall.names_brand')}</dt><dd class="rh-brands">${fams.map(rhBrand).join('')}</dd>` : ''}
          <dt>${T('recall.plant')}</dt><dd class="rh-plants">${d.plants.length ? d.plants.map(p => `<div class="rh-plant">${picon('sm')}<div class="pmeta">${plantName(p.code, p.name, p.town, {href: '#/plant/'+encodeURIComponent(p.code), cls: 'lg'})}<span class="pcnt">${sisOne ? `<span data-sisn>${cnt(d.sibling_totals.total, 'sisters')}</span>` : cnt(p.products,'products')} · ${cnt(sisOne ? sibFamCount(d.siblings) : p.families,'families')} · ${cnt(p.countries,'countries')}</span>${/^FR-/.test(p.code) ? `<span class="insp-slot" data-insp="${esc(p.code)}" hidden></span>` : ''}</div></div>`).join('') : r.health_mark ? `<span class="mono">${esc(r.health_mark)}</span>` : `<span class="nohm">${T('recall.no_plant_named')}</span>`}</dd>
          ${r.distributors ? `<dt>${T('recall.sold_by')}</dt><dd>${esc(cap(r.distributors))}</dd>` : ''}
          ${r.link ? `<dt>${T('recall.link')}</dt><dd><span class="rls">${rhLinks(r.link)}</span></dd>` : ''}
        </dl>
        <div class="row-end">
          ${r.url ? `<a class="btn red sm" href="${esc(r.url)}" target="_blank" rel="noopener">${T('recall.notice')} ↗</a>` : ''}
          ${d.cascade ? `<a class="btn sm" href="#/cascade/${encodeURIComponent(d.cascade.plant)}/${d.cascade.start}">${T('recall.replay_btn')} ▸</a>` : ''}
          ${linked ? `<a class="btn sm" href="#/assortment?recall=${encodeURIComponent(r.id || id)}">${T('as.from_recall')} →</a>` : ''}
        </div>
      </div>
    </article>
    ${rOn ? '<section class="rings rg-wait" id="rings" aria-label="' + esc(tx('rg.eyebrow')) + '"></section>' : ''}
    ${linked ? `${likelySection(d)}<div class="rdyn" id="rdyn"></div>${goFurther(r, f)}<div class="rdyn" id="rdtail"></div>` : `${brandOnlyCard(d)}${terminal(base.queries)}`}`);
  wireHeroPhoto();
  if(rOn) ringsShow(id, d, f);
  if(!linked) return;
  if(d.plants.length) cascade().then(cj => { if(!cj) return; nextHtml[id] = nextCard(cj, d); const el = document.getElementById('nextc'); if(el) el.innerHTML = nextHtml[id]; });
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
    ringsShow(id, d, g);   /* the rings count own recalls up to the same day */
    bar.setAttribute('aria-busy', 'true'); dyn.classList.add('busy');
    let jj = base, ok = true;
    if(filtOn(g)){ try{ jj = await api('/api/recall/'+encodeURIComponent(id)+filtQs(g)); }catch(e){ jj = null; } ok = !!jj && filtMatch(jj.data, g); }
    if(seq !== filtSeq || !document.body.contains(dyn)) return;
    if(!ok){ jj = base; cur = NOFILT; sync(cur); setRecallUrl(id, cur); recallQs[id] = ''; noteEl.hidden = false; ringsShow(id, d, cur); }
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
    <div class="wn-top">${n.date ? `<span class="wdate">${flag(n.country || 'FR')}${fdate(n.date)}</span>` : ''}${relBadge(n.days_after)}</div>
    <h3>${n.title ? ntitle(n) : `${T('plant.recall_fallback')} <span class="mono">${esc(n.id)}</span>`}</h3>
    ${n.fiche || sale || n.reason ? `<dl class="facts">
      ${n.fiche ? `<dt>${T('why.fiche')}</dt><dd class="mono">${esc(n.fiche)}</dd>` : ''}
      ${sale ? `<dt>${T('why.sale')}</dt><dd>${sale}</dd>` : ''}
      ${n.reason ? `<dt>${T('recall.reason')}</dt><dd lang="${esc(noticeLang(n))}">${esc(cap(n.reason))}</dd>` : ''}
    </dl>` : ''}
    ${lots}
    ${n.url ? `<a class="btn red sm" href="${esc(n.url)}" target="_blank" rel="noopener">${T('recall.notice')} ↗</a>` : ''}
  </article>`;
}
/* the explanation chain: the typed shortest path from the recall to the product (WHY_QUERY), hop by hop */
const REL_DIR = {AT_PLANT: ['Recall', 'Plant'], RECALLS: ['Recall', 'Product'], MADE_AT: ['Product', 'Plant'], HAS_BRAND: ['Product', 'Brand'], IN_FAMILY: ['Brand', 'BrandFamily']};
function chainStrip(c){
  const hops = algList(c && c.hops), rels = algList(c && c.rels);
  if(hops.length < 2 || rels.length !== hops.length - 1) return '';
  const node = h => `<span class="ch-n k-${esc(String(h.kind || '').toLowerCase())}"><small>${T('chain.k_' + h.kind)}</small><b>${esc(h.kind === 'Plant' ? codeTxt(h.key) : cap(h.name || h.key))}</b>${h.kind === 'Plant' && h.name ? `<i>${esc(h.name)}</i>` : ''}</span>`;
  const edge = (rt, a) => { const dir = REL_DIR[rt] || [], fwd = dir[0] === a.kind; return `<span class="ch-e"><span class="mono">${fwd ? '' : '←'}${esc(rt)}${fwd ? '→' : ''}</span><small>${T('chain.' + rt)}</small></span>`; };
  return `<section class="card chain"><div class="eyebrow"><i data-eb="chain.eyebrow"></i>${T('chain.eyebrow', {n: rels.length})}</div>
    <div class="ch-row">${hops.map((h, i) => (i ? edge(rels[i - 1], hops[i - 1]) : '') + node(h)).join('')}</div>
    <p class="fnote">${T('chain.note')}</p></section>`;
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
    <header class="whead"><div class="eyebrow"><i data-eb="why.eyebrow"></i>${T('why.eyebrow')}</div>
      <h1>${esc(cap(p.name) || t('product.unnamed'))}</h1>
      <p class="lead">${T('why.lead')}</p></header>
    ${chainStrip(d.chain)}
    <section class="card whypath">
      <div class="wstep wrecall">
        <div class="wk"><span class="wn">1</span>${T('why.step_recall')}</div>
        <a class="wimg" href="#/recall/${encodeURIComponent(p.recall)}${recallQs[rid] || ''}">${pimg(rimg)}${imgCredit(rimg, p.recall_authority)}<span class="tag">${T('recall.tag')}</span></a>
        <div class="wt">${ntitle({title: p.title, title_en: p.recall_title_en, lang: p.recall_lang, country: p.recall_country, authority: p.recall_authority})}</div>
        <div class="wsub">${noticeLine({country: p.recall_country, authority: p.recall_authority, date: p.date})}${rn.fiche ? ` · <span class="mono">${esc(rn.fiche)}</span>` : ''}</div>
      </div>
      <div class="wlink wl-rp"><div class="warrow">${ICON_ARROW}</div>
        <p class="proof">${ICON_CHECK}<span>${T('why.proof_mark_html', {mark})}</span></p>
        ${p.url ? `<a class="plink" href="${esc(p.url)}" target="_blank" rel="noopener">${T('recall.notice')} ↗</a>` : ''}</div>
      <div class="wstep wplant">
        <div class="wk"><span class="wn">2</span>${T('why.step_plant')}</div>
        <div class="ovrow">${picon('sm')}${plantName(p.plant, p.plant_name, p.plant_town, {href: '#/plant/'+encodeURIComponent(p.plant), cls: 'lg'})}</div>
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
      <div class="plid">${picon()}<div class="plid-t">${plantName(p.plant, p.plant_name, p.plant_town)}<div class="ctry">${flag(p.country)}${esc(country(p.country))}</div></div></div>
      <div class="info">
        <div class="nums"><div class="mini pink"><b>${fmt(p.families)}</b><span>${lbl(p.families,'families')}</span></div><div class="mini"><b>${fmt(p.countries)}</b><span>${lbl(p.countries,'countries')}</span></div><div class="mini"><b>${fmt(p.products)}</b><span>${lbl(p.products,'products')}</span></div>${p.recalls ? `<div class="mini" style="color:var(--red)"><b>${fmt(p.recalls)}</b><span>${lbl(p.recalls,'recalls')}</span></div>` : ''}</div>
        <div class="chips">${(p.sample_families||[]).slice(0,7).map(f => chip(f)).join('')}</div>
      </div></a>`).join('');
  view.innerHTML = wrap(`<div class="shead"><div><div class="eyebrow"><i data-eb="plants.eyebrow"></i>${T('plants.eyebrow')}</div><h2>${T('plants.title')}</h2>
      <p>${T('plants.intro')}</p><p class="plinks"><a class="lnkbtn" href="#/brands">${T('brands.link')} →</a></p></div>
      <div class="legend" style="border:0;padding:0">${LEG.retail}${LEG.big}${LEG.other}</div></div>
    <div class="grid g2">${cards}</div>${terminal(j.queries)}`);
}

/* plants that make products for the same brand families (retailers and "sans marque" left out): NETWORK_QUERY */
const netPlant = p => `<a class="card netpl" href="#/plant/${encodeURIComponent(p.plant)}">
  <span class="np-n">${picon('xs')}${plantName(p.plant, p.plant_name, p.plant_town, {cls: 'sm'})}</span>
  <span class="np-f">${algList(p.families).slice(0, 3).map(f => chip(f, famType(f) + ' nl')).join('')}${p.shared_families > 3 ? `<span class="chip plain">+${fmt(p.shared_families - 3)}</span>` : ''}</span>
  <span class="np-s">${flag(p.country)}${T('net.shared', {n: Number(p.shared_families) || 0})}${p.recent_recalls ? ` · <span class="rc">${T('net.recent', {n: p.recent_recalls})}</span>` : ''}</span></a>`;
function networkSection(d){
  const n = d.network, list = algList(n && n.plants).filter(p => p.plant);
  if(!list.length) return '';
  return `<section class="pv-sec netsec">${pvHead(T('net.eyebrow'), T('net.h'), T('net.sub', {date: I.date(n.since)}))}
    <div class="grid g3 netgrid">${list.map(netPlant).join('')}</div></section>`;
}
async function viewPlant(code){
  setTab('plants');
  loading(t('plant.loading', {code}));
  let j;
  try{ j = await api('/api/plant/'+encodeURIComponent(code)+'?lang='+encodeURIComponent(I.lang())); }catch(e){ view.innerHTML = wrap(`<a class="back" href="#/plants">← ${T('plant.back')}</a><div class="empty">${T('plant.not_found')}</div>`); return; }
  const d = j.data, p = d.plant;
  const famCounts = {}; d.families.forEach(f => famCounts[f.name] = f.products);
  const keyToName = {}; d.families.forEach(f => keyToName[f.key] = f.name);
  const links = d.links.filter(l => keyToName[l.family]).map(l => ({family:keyToName[l.family], country:country(l.country || l.country_name), products:l.products}));
  const imgs = {}; const byNorm = {}; d.families.forEach(f => byNorm[norm(f.name)] = f.name);
  d.products.forEach(pr => (pr.brands||[]).forEach(b => { const n = byNorm[norm(b)]; if(n && !imgs[n] && pr.image) imgs[n] = pr.image; }));
  const maxN = Math.max(1, ...d.families.map(f => f.products));
  const fbars = d.families.slice(0, 14).map(f => `<a class="fbar ${famType(f.name)}" href="${brandHref(f.key)}" title="${T('bp.open', {name: f.name})}"><div class="nm"><span class="fn">${flogo(f.name)}<span class="t">${esc(f.name)}</span></span><div class="track"><i style="width:${Math.max(3, 100*f.products/maxN).toFixed(1)}%"></i></div></div><b>${fmt(f.products)}</b></a>`).join('');
  const fkeys = {}; d.families.forEach(f => { fkeys[f.name] = f.key; });
  const one = listLangs(d.recalls);
  const recalls = d.recalls.length ? d.recalls.map(r => `<a class="list-item" href="#/recall/${encodeURIComponent(r.id)}"><div class="d">${flag(r.country || 'FR')}${fdate(r.date)}</div><div class="t">${ntitle(r, {badge: !one, fallback: t('plant.recall_fallback')})}</div><div class="r" lang="${esc(noticeLang(r))}">${esc(cap(r.reason))}</div></a>`).join('') : `<div class="empty" style="padding:4px 0 0">${T('plant.no_recall')}</div>`;
  const kind = T(p.kind === 'packager' ? 'plant.kind_packager' : 'plant.kind_approved');
  const site = plantSite(p.name, p.town);
  view.innerHTML = wrap(`<a class="back" href="#/plants">← ${T('plant.back')}</a>
    <div class="phead plhead"><div class="ovrow">${picon('lg')}</div><div class="k"><div class="eyebrow"><i></i>${kind} · ${flag(p.country)}${esc(country(p.country))} · <a href="/static/map/index.html#${encodeURIComponent(p.code)}">${T('plant.see_map')}</a></div>
      <h1 class="pl-name">${plantName(p.code, p.name, p.town, {nocode: true})}</h1>
      <div class="pl-sub">${oval(p.code, 'mini')}<span>${T('plant.title', {families: I.raw(cnt(p.families,'families')), countries: I.raw(cnt(p.countries,'countries'))})}</span></div>${p.country === 'FR' ? `<div class="insp-slot" data-insp="${esc(p.code)}" hidden></div>` : ''}</div></div>
    <div class="card kpis">
      <div class="kpi pink"><b data-count="${p.families}">${fmt(p.families)}</b><span>${lbl(p.families,'families')}</span></div>
      <div class="kpi"><b data-count="${p.brands}">${fmt(p.brands)}</b><span>${lbl(p.brands,'brands')}</span></div>
      <div class="kpi teal"><b data-count="${p.countries}">${fmt(p.countries)}</b><span>${lbl(p.countries,'countries')}</span></div>
      <div class="kpi blue"><b data-count="${p.products}">${fmt(p.products)}</b><span>${lbl(p.products,'products')}</span></div>
      ${(() => { const nr = Math.max(Number(p.recalls) || 0, d.recalls.length); return `<div class="kpi ${nr ? 'red' : ''}"><b data-count="${nr}">${fmt(nr)}</b><span>${lbl(nr,'recalls')}</span></div>`; })()}
    </div>
    <div class="split">
      ${netCard(T('plant.net_title'), T('plant.net_sub'), LEG.plant + LEG.retail + LEG.big + LEG.other + LEG.country)}
      <aside class="card side"><div class="h3">${T('plant.families_h')}</div>${fbars}
        <div class="h3" style="margin-top:26px">${T('plant.recalls_h')}${d.recalls.length ? listSrc(d.recalls) : ''} ${d.recalls.length ? `<span class="n">${fmt(Math.max(Number(p.recalls) || 0, d.recalls.length))}</span>` : ''}</div>${recalls}${Number(p.recalls) > d.recalls.length ? `<p class="pl-capped">${T('plant.recalls_shown', {n: d.recalls.length, total: Number(p.recalls)})}</p>` : ''}</aside>
    </div>
    ${networkSection(d)}
    ${plantScores(d.scores)}
    ${plantAdditives(d.additives, true) ? `<section class="card psc pv-add pl-add"><h3 class="psc-h">${T('add.here_h')}</h3>${plantAdditives(d.additives, true)}</section>` : ''}
    <div class="shead" style="padding-top:40px"><div><div class="eyebrow"><i data-eb="plant.products_eyebrow"></i>${T('plant.products_eyebrow')}</div><h2>${T('plant.products_title', {products: I.raw(cnt(p.products,'products'))})}</h2></div></div>
    ${prodGrid(d.products, '', false, 16, Number(p.products) || 0)}
    ${terminal(j.queries)}`);
  countUp(view);
  buildGraph($('#graph'), [{id:'p:'+p.code, label:plantLabel(p.code, p.name), kind:'plant', level:4}], famCounts, links, [], {imgs, keys: fkeys});
}

/* ---------- Inspections (#/inspections): official food safety inspection results (Alim'confiance, French Ministry of
   Agriculture, DGAL, Licence Ouverte) next to each French plant's recalls. Joined by approval number: the record's
   72331001 is the oval mark FR 72.331.001 CE. Precomputed into /static/data/inspections.json by scripts/inspections_build.py
   (the API is not used). Names come from the official list of approved plants only, never from the inspection file. ---------- */
const INSP_URL = '/static/data/inspections.json?v=2';
const INSP_EX = 'FR-72-331-001';   /* BAHIER, the plant of recall 4157 (DOOR_RECALL) */
const GRADE_KEY = {1: 'very_satisfactory', 2: 'satisfactory', 3: 'to_improve', 4: 'urgent'};
let INSP = null, INSP_P = null;
const inspLoad = () => INSP ? Promise.resolve(INSP) : (INSP_P || (INSP_P = fetch(INSP_URL)
  .then(r => { if(!r.ok) throw new Error('inspections ' + r.status); return r.json(); })
  .then(j => (INSP = j)).catch(e => { INSP_P = null; throw e; })));
/* a grade: four bars (four for "very satisfactory", one for "urgent corrections"), the official words, the date */
const gradeChip = (g, d, o) => {
  o = o || {};
  if(!g) return `<span class="ig ig-0">${T('insp.none')}</span>`;
  return `<span class="ig ig-${g}${o.cls ? ' ' + o.cls : ''}" title="${T('insp.grade_title')}"><span class="ig-b" aria-hidden="true">${[1, 2, 3, 4].map(i => `<i${i <= 5 - g ? ' class="on"' : ''}></i>`).join('')}</span><span class="ig-t">${T('insp.g.' + GRADE_KEY[g])}</span>${d ? `<span class="ig-d">${fdate(d)}</span>` : ''}</span>`;
};
/* plant page and recall page: the plant's last inspection result, when one was published in the last 12 months */
function inspFill(){
  const els = Array.from(document.querySelectorAll('[data-insp]:not([data-insp-done])'));
  if(!els.length) return;
  els.forEach(el => { el.dataset.inspDone = '1'; });
  inspLoad().then(d => els.forEach(el => {
    const r = d.plants[el.dataset.insp]; if(!r || !r.grade || !el.isConnected) return;
    const last = r.insp[r.insp.length - 1];
    el.innerHTML = `<a class="ig-link" href="#/inspections">${gradeChip(r.grade, last.d)}<span class="ig-src">${T('insp.badge_src')}</span></a>`;
    el.hidden = false;
  })).catch(() => {});
}
const inspNorm = s => String(s ?? '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
const inspRow = (r, o) => {
  o = o || {};
  const last = r.insp ? r.insp[r.insp.length - 1] : null;
  const lr = r.last_recall;
  return `<div class="iw-row${r.grade ? '' : ' iw-noinsp'}">
    ${o.date && lr ? `<a class="iw-date" href="#/recall/${encodeURIComponent(lr.id)}" title="${T('insp.open_recall')}">${fdate(lr.date)}</a>` : ''}
    <a class="iw-plant" href="#/plant/${encodeURIComponent(r.code)}">${picon('xs')}${plantName(r.code, r.name, r.town, {cls: 'sm'})}</a>
    <span class="iw-n iw-rec"><b>${fmt(r.recalls)}</b> ${esc(t('lbl.recalls', {n: Number(r.recalls) || 0}))}</span>
    <span class="iw-n"><b>${fmt(r.products)}</b> ${esc(t('lbl.products', {n: Number(r.products) || 0}))}</span>
    <span class="iw-g">${gradeChip(r.grade, last && last.d)}</span></div>`;
};
async function viewInspections(seq){
  setTab('inspections');
  loading(t('insp.loading'));
  let d;
  try{ d = await inspLoad(); }catch(e){ console.warn(e); view.innerHTML = wrap(`<div class="empty">${T('insp.no_data')}</div>`); return; }
  if(seq !== routeSeq) return;
  document.title = t('insp.doc_title');
  const s = d.stats, m = d.meta, ex = d.plants[INSP_EX];
  const pctOf = (a, b) => I.num(b ? a / b : 0, {style: 'percent', maximumFractionDigits: 0});
  /* 1. the hero: what is joined, three numbers, the example plant */
  const exCard = ex ? `<aside class="ih-ex">
      <div class="ih-ex-k">${T('insp.ex_eb')}</div>
      <a class="ih-ex-p" href="#/plant/${encodeURIComponent(ex.code)}">${picon('sm')}${plantName(ex.code, ex.name, ex.town, {cls: 'lg'})}</a>
      <div class="ih-ex-rows">
        <div class="ih-ex-r rec"><b data-count="${ex.recalls}">${fmt(ex.recalls)}</b><span>${T('insp.ex_recalls', {n: ex.recalls})}</span></div>
        <div class="ih-ex-r"><b data-count="${ex.products}">${fmt(ex.products)}</b><span>${T('insp.ex_products', {f: ex.families})}</span></div>
        <div class="ih-ex-r grade"><span class="ih-ex-gl">${T('insp.ex_insp', {n: ex.insp.length})}</span>${ex.insp.slice().reverse().map(i => gradeChip(i.g, i.d)).join('')}</div>
      </div>
      <p class="ih-ex-note">${T('insp.ex_note', {n: fmt(ex.recalls), y: String(ex.first_recall || '').slice(0, 4)})}</p>
      <a class="lnkbtn" href="#/recall/${encodeURIComponent(DOOR_RECALL)}">${T('insp.ex_open')} →</a></aside>` : '';
  const hero = `<section class="ih">
    <div class="ih-txt">
      <div class="eyebrow"><i data-eb="insp.eyebrow"></i>${T('insp.eyebrow')}</div>
      <h1>${T('insp.title')}</h1>
      <p class="ih-lead">${T('insp.lead')}</p>
      <div class="ih-join" aria-label="${T('insp.join_aria')}"><span class="ih-join-a">${oval(INSP_EX)}<small>${T('insp.join_pack')}</small></span><span class="ih-join-eq" aria-hidden="true">=</span><span class="ih-join-b"><code>72331001</code><small>${T('insp.join_record')}</small></span></div>
      <p class="ih-kpis"><span><b data-count="${s.inspected}">${fmt(s.inspected)}</b> ${T('insp.kpi_inspected', {n: s.plants_fr})}</span><span><b data-count="${s.inspections}">${fmt(s.inspections)}</b> ${T('insp.kpi_inspections')}</span><span><b data-count="${s.watch}">${fmt(s.watch)}</b> ${T('insp.kpi_watch')}</span></p>
    </div>${exCard}</section>`;
  /* 2. two signals: share of plants with a recall on record, by lowest grade over the 12 months */
  const bg = s.by_grade.filter(g => g.plants);
  const big = bg.filter(g => g.plants >= 20), small = bg.filter(g => g.plants < 20);
  const maxShare = Math.max(0.01, ...big.map(g => g.with_recall / g.plants));
  const sig = `<section class="isec card">
    <div class="eyebrow"><i data-eb="insp.sig_eb"></i>${T('insp.sig_eb')}</div>
    <h2>${T('insp.sig_h')}</h2><p class="isec-sub">${T('insp.sig_sub')}</p>
    <div class="isig">${big.map(g => { const sh = g.with_recall / g.plants; return `<div class="isig-r">
      <span class="isig-l">${gradeChip(g.code)}</span>
      <span class="isig-track"><i class="ig-fill-${g.code}" style="width:${(100 * sh / maxShare * 0.92).toFixed(1)}%"></i></span>
      <span class="isig-v"><b>${pctOf(g.with_recall, g.plants)}</b><small>${T('insp.sig_row', {a: fmt(g.with_recall), b: fmt(g.plants)})}</small></span></div>`; }).join('')}
    ${small.map(g => `<p class="isig-few">${gradeChip(g.code)} ${T('insp.sig_few', {a: fmt(g.with_recall), b: fmt(g.plants)})}</p>`).join('')}</div>
    <p class="isec-note">${T('insp.sig_note')}</p></section>`;
  /* 3. where to look first: plants recalled in the last 90 days, last recall first */
  const W = d.watch, nNo = W.filter(r => !r.grade).length;
  const watch = `<section class="isec card" id="insp-watch">
    <div class="eyebrow"><i data-eb="insp.watch_eb"></i>${T('insp.watch_eb')}</div>
    <h2>${T('insp.watch_h', {n: fmt(W.length), since: I.date(m.recent_since)})}</h2>
    <p class="isec-sub">${T('insp.watch_sub_html')} <a href="#/cascades">${T('insp.watch_how')} →</a></p>
    <div class="ifil" role="group" aria-label="${T('insp.filter_aria')}">
      <button type="button" class="on" data-wf="all">${T('insp.f_all')} <small>${fmt(W.length)}</small></button>
      <button type="button" data-wf="none">${T('insp.f_none')} <small>${fmt(nNo)}</small></button>
      <button type="button" data-wf="insp">${T('insp.f_insp')} <small>${fmt(W.length - nNo)}</small></button></div>
    <div class="iw-head" aria-hidden="true"><span>${T('insp.col_recall')}</span><span>${T('insp.col_plant')}</span><span>${T('insp.col_recalls')}</span><span>${T('insp.col_products')}</span><span>${T('insp.col_grade')}</span></div>
    <div class="iw-list" data-wlist></div><p class="imore-w"><button type="button" class="imore" data-wmore hidden></button></p></section>`;
  /* 4. every inspected plant, searchable */
  const ALL = Object.values(d.plants).sort((a, b) => (b.recalls - a.recalls) || (b.products - a.products));
  const allSec = `<section class="isec card" id="insp-all">
    <div class="eyebrow"><i data-eb="insp.all_eb"></i>${T('insp.all_eb')}</div>
    <h2>${T('insp.all_h', {n: fmt(ALL.length)})}</h2>
    <div class="ifind"><input type="search" data-afind placeholder="${T('insp.search_ph')}" aria-label="${T('insp.search_ph')}">
      <div class="ifil" role="group" aria-label="${T('insp.filter_aria')}"><button type="button" class="on" data-ag="0">${T('insp.f_all')}</button>${[1, 2, 3, 4].map(g => `<button type="button" data-ag="${g}">${T('insp.g.' + GRADE_KEY[g])}</button>`).join('')}</div></div>
    <div class="iw-head iw-head-all" aria-hidden="true"><span>${T('insp.col_plant')}</span><span>${T('insp.col_recalls')}</span><span>${T('insp.col_products')}</span><span>${T('insp.col_grade')}</span></div>
    <div class="iw-list iw-all" data-alist></div><p class="imore-w"><button type="button" class="imore" data-amore hidden></button></p></section>`;
  /* 5. source and method */
  const how = `<details class="isec card ihow"><summary>${T('insp.how_h')}</summary><div class="ihow-b">${T('insp.how_html', {from: I.date(m.window[0]), to: I.date(m.window[1]), fetched: I.date(m.fetched), matched: fmt(s.inspected), plants: fmt(s.plants_fr), until: I.date(m.recalls_until)})}
    <p><a href="${esc(m.url)}" target="_blank" rel="noopener">${T('insp.how_src')} ↗</a></p></div></details>`;
  view.innerHTML = wrap(`<div class="insp">${hero}${sig}${watch}${allSec}${how}</div>`);
  countUp(view);
  /* filters of the watch list */
  const wl = view.querySelector('[data-wlist]'), wmore = view.querySelector('[data-wmore]');
  let wf = 'all', wall = false;
  const wdraw = () => {
    const rows = W.filter(r => wf === 'all' || (wf === 'none' ? !r.grade : !!r.grade)), cut = wall ? rows.length : 15;
    wl.innerHTML = rows.slice(0, cut).map(r => inspRow(r, {date: true})).join('');
    wmore.hidden = rows.length <= cut; if(rows.length > cut) wmore.textContent = t('insp.more_all', {n: fmt(rows.length)});
  };
  view.querySelectorAll('[data-wf]').forEach(b => b.addEventListener('click', () => {
    view.querySelectorAll('[data-wf]').forEach(x => x.classList.toggle('on', x === b)); wf = b.dataset.wf; wdraw(); }));
  wmore.addEventListener('click', () => { wall = true; wdraw(); });
  wdraw();
  /* search and grade filter of all inspected plants, 25 at a time */
  const al = view.querySelector('[data-alist]'), more = view.querySelector('[data-amore]'), fin = view.querySelector('[data-afind]');
  const IDX = ALL.map(r => inspNorm([r.name, r.town, r.code, r.code.replace(/[^0-9A-Z]/g, ''), r.code.replace(/-/g, '.')].join(' ')));
  let grade = 0, shown = 25, rows = ALL;
  const draw = () => {
    const q = inspNorm(fin.value);
    rows = ALL.filter((r, i) => (!grade || r.grade === grade) && (!q || IDX[i].includes(q)));
    al.innerHTML = rows.length ? rows.slice(0, shown).map(r => inspRow(r)).join('') : `<div class="empty">${T('insp.empty')}</div>`;
    const left = rows.length - shown; more.hidden = left <= 0; if(left > 0) more.textContent = t('insp.more', {n: fmt(Math.min(25, left)), total: fmt(rows.length)});
  };
  fin.addEventListener('input', () => { shown = 25; draw(); });
  view.querySelectorAll('[data-ag]').forEach(b => b.addEventListener('click', () => {
    view.querySelectorAll('[data-ag]').forEach(x => x.classList.toggle('on', x === b)); grade = Number(b.dataset.ag) || 0; shown = 25; draw(); }));
  more.addEventListener('click', () => { shown += 25; draw(); });
  draw();
}

/* ---------- Cascades ---------- */
async function viewCascades(){
  setTab('cascades');
  loading(t('cascades.loading'));
  const j = await api('/api/cascades/top?limit=30');
  const cards = j.data.cascades.map(c => `
    <a class="card ccard" href="#/cascade/${encodeURIComponent(c.plant)}/${c.start}">
      <div class="top"><div class="ovrow">${picon('sm')}${plantName(c.plant, c.plant_name, c.plant_town)}</div><div class="when">${T('cascades.from_to_html', {start: I.raw(fdate(c.start)), end: I.raw(fdate(c.end))})}</div></div>
      <div class="nums" style="display:flex;gap:22px"><div class="mini" style="color:var(--red)"><b>${fmt(c.brands)}</b><span>${lbl(c.brands,'brands_recalled')}</span></div><div class="mini"><b>${fmt(c.notices)}</b><span>${lbl(c.notices,'notices')}</span></div><div class="mini"><b>${fmt(c.days)}</b><span>${lbl(c.days,'days')}</span></div></div>
      <div class="chips">${(c.sample_brands||[]).slice(0,6).map(b => chip(cap(b), famType(cap(b)) + ' nl')).join('')}</div>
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
    <div class="phead"><div class="ovrow">${picon('lg')}${plantName(p.code, p.name, p.town, {href: '#/plant/'+encodeURIComponent(p.code), cls: 'xl'})}</div><div class="k"><div class="eyebrow"><i style="background:var(--red);box-shadow:0 0 0 4px var(--red-a)"></i>${T('cascade.eyebrow')} · ${cnt(tl.length,'notices')} · ${cnt(recalledNames.size,'brands')} · ${cnt(maxDay,'days')}</div>
      <h1 class="dz">${T('cascade.title_html')}</h1>
      <p class="dzp">${T('cascade.lead_html', {k: knownRecalled, n: recalledNames.size, d1: I.raw(fdate(tl[0] && tl[0].date)), d2: I.raw(fdate(tl.length && tl[tl.length-1].date)), code: I.raw(`<span style="white-space:nowrap">${esc(plantShort(p.code, p.name))}</span>`)})}</p></div></div>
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
      <aside class="card side" id="notices"><div class="h3">${T('cascade.notices_h')}${listSrc(tl)} <span class="n">${tl.length}</span></div>
        ${tl.map((t,i) => `<div class="notice" data-i="${i}"><div class="d"><b>${T('cascade.day', {d: t.day})}</b> · ${flag(t.country || 'FR')}${fdate(t.date)}</div><a class="t" href="#/recall/${encodeURIComponent(t.id)}">${ntitle(t, {badge: !listLangs(tl)})}</a><div class="chips">${t.families.map(f => chip(f.name, 'red') + (f.in_graph ? '' : `<span class="chip plain">${T('cascade.not_in_off')}</span>`)).join('')}</div></div>`).join('')}
      </aside>
    </div>
    ${terminal(j.queries)}`);
  const ckeys = {}; d.families.forEach(f => { ckeys[f.name] = f.key; });
  buildGraph($('#graph'), [{id:'p:'+p.code, label:plantLabel(p.code, p.name), kind:'plant', level:4}], famCounts, links, [], {keep: recalledNames, ghosts, max: 30, imgs, keys: ckeys, nolink: ghosts});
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

/* ---------- the consumer entry point: scan a barcode (scan.js), then its product page #/product/<barcode> ---------- */
/* Answer of /api/product: verdict (recalled or not), the product, the plant that made it, its sister products under other
   brands, allergens, scores, additives (when the API sends them), the plant's recalls, then the Cypher terminal.
   Without the route (older API, static copy): a search fallback, never a broken page. */
const ICON_SCAN = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 8V5.5A2.5 2.5 0 0 1 5.5 3H8M16 3h2.5A2.5 2.5 0 0 1 21 5.5V8M21 16v2.5a2.5 2.5 0 0 1-2.5 2.5H16M8 21H5.5A2.5 2.5 0 0 1 3 18.5V16"/><path d="M7 8v8M10 8v8M13.5 8v8M17 8v8"/></svg>';
const ICON_OK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>';
/* the brand name lives in index.html (meta application-name, next to the title) and in assets/manifest.json */
const brandName = () => { const m = document.querySelector('meta[name="application-name"]'); return (m && m.content) || document.title; };
let routeSeq = 0;
const prodCache = new Map();
const OFF_URL = code => 'https://world.openfoodfacts.org/product/' + encodeURIComponent(code);
/* Open Food Facts' own "add a product" entry (the form behind their Add a product page): sign-in, then the new product with this barcode */
const OFF_ADD = code => 'https://world.openfoodfacts.org/cgi/product.pl?type=search_or_add&action=process&code=' + encodeURIComponent(code);
/* official name and town of a French plant (DGAL lists), when the API sends them; the name is null on purpose for farms */
function plantSite(name, town){
  name = niceName(name); town = String(town ?? '').trim();
  if(!town) return name ? esc(name) : '';
  return name ? T('plant.site', {name, town}) : T('plant.site_town', {town});
}
function madeBy(pl){
  const name = niceName(pl.name), town = String(pl.town ?? '').trim();
  if(!town) return name ? esc(name) : '';
  return name ? T('plant.made_by', {name, town}) : T('plant.made_in', {town});
}
/* the plant's recalls other than this barcode's own: the list is capped by the API, the plant count is not */
const plantOtherRecalls = d => Math.max(algList(d.plant_recalls).length, algList(d.plants).reduce((a, p) => a + (Number(p.recalls) || 0), 0) - algList(d.own_recalls).length);
const pvHead = (eyebrow, h, sub, rec) => `<div class="pv-head"><div class="eyebrow"><i${rec ? ' class="rec"' : ''}></i>${eyebrow}</div><h2>${h}</h2>${sub ? `<p>${sub}</p>` : ''}</div>`;
const pvTwo = (a, b) => a && b ? `<div class="pv-two">${a}${b}</div>` : (a || b);

function scanBand(){
  return `<section class="scanband" aria-labelledby="sb-t">
    <div class="sb-ic sb-mas" aria-hidden="true"><img class="sb-mascot" src="/static/assets/whopakit-symbol.svg" alt="" width="132" height="163" decoding="async"></div>
    <div class="sb-tx"><div class="eyebrow"><i data-eb="scan.home_eyebrow"></i>${T('scan.home_eyebrow')}</div><h2 id="sb-t">${T('scan.home_title')}</h2><p>${T('scan.home_sub')}</p></div>
    <div class="sb-acts">
      <button type="button" class="btn primary sb-cta" data-scan="camera">${ICON_SCAN}<span>${T('scan.cta')}</span></button>
      <div class="sb-alt"><button type="button" class="lnkbtn" data-scan="type">${T('scan.type')}</button><button type="button" class="lnkbtn" data-scan="photo">${T('scan.photo_short')}</button></div>
      <button type="button" class="lnkbtn sb-install" data-install>${T('scan.install')}</button>
      <p class="sb-ios">${T('scan.install_ios')}</p>
    </div></section>`;
}

/* the recalled lots, as published: the first four, the others behind a button (a notice can list dozens) */
function lotsTable(lots){
  const FIRST = 4, extra = lots.length - FIRST > 1 ? lots.length - FIRST : 0;
  return `<div class="lots-wrap${extra ? ' cut' : ''}"><table class="lots"><thead><tr><th>${T('why.lot')}</th><th>${T('why.date_type')}</th><th>${T('why.date')}</th></tr></thead><tbody>${lots.map((l, i) => `<tr${extra && i >= FIRST ? ' class="x"' : ''}><td class="mono">${l.lot ? `<span lang="fr">${esc(l.lot)}</span>` : `<span class="blank">${T('why.lot_blank')}</span>`}</td><td lang="fr">${esc(l.date_type)}</td><td class="mono">${fdate(l.date)}</td></tr>`).join('')}</tbody></table></div>${extra ? `<button type="button" class="lnkbtn vd-lots" data-lotsall>${T('verdict.lots_all', {n: lots.length})}</button>` : ''}`;
}
/* ---------- the barcode is not enough: recalls limited to one plant ----------
   Some official notices say that only packs bearing a given oval (or a given code printed after the barcode) are
   concerned, because the same barcode is made by several producers ("partage de marché"). Those notices are listed in
   static/data/recall_oval_scope.json (built from the notice text by written rules, hand-checked).
   For such a barcode the answer depends on the oval on the pack, never on the barcode alone. The other plants of the
   barcode come from the product's own MADE_AT plants (Open Food Facts); a plant in the town of the concerned mark is
   never called "not concerned" (FR-25-155-001 and EMB-25155 are the same commune). A notice of the same barcode that
   gives the same oval in its health mark field (scope_kind "same_mark", e.g. 17473 next to 17265) joins the group, but
   only for the barcodes listed under by_gtin and only next to an explicit notice. */
const OVS_V = '2';
let ovsP = null;
const ovsLoad = () => ovsP || (ovsP = fetch('/static/data/recall_oval_scope.json?v=' + OVS_V).then(r => r.ok ? r.json() : null).then(j => j && j.notices ? j : null).catch(() => null));
/* English text when a cached dictionary does not have the keys yet (static/i18n/*.json carry them) */
const OVS_EN = {
  'product.made_other': 'One of the plants that make this barcode. The recall names another one: {marks}.',
  'ovs.tag': 'Recall limited to one plant', 'ovs.tag_code': 'Recall limited by a code on the pack',
  'ovs.check': 'Check the oval on your pack', 'ovs.check_code': 'Check the code after the barcode',
  'ovs.only': 'Only packs marked {marks} are concerned by this recall.',
  'ovs.only_code': 'Only packs with the code {codes} printed after the barcode are concerned by this recall.',
  'ovs.undetermined': 'Plant undetermined: check the oval mark',
  'ovs.undetermined_sub': 'The barcode alone cannot tell which plant made your pack. This recall only covers packs marked {marks}.',
  'ovs.undetermined_code': 'Undetermined: check the code after the barcode',
  'ovs.undetermined_code_sub': 'The barcode alone is not enough. This recall only covers packs with the code {codes} printed after the barcode.',
  'ovs.match_sub': 'Your pack carries {what}. Compare the lot and the date with the official notice.',
  'ovs.other': 'Not concerned by this notice', 'ovs.other_n': 'Not concerned by these notices',
  'ovs.other_sub': 'This recall only covers packs marked {what}.', 'ovs.other_sub_n': 'These recalls only cover packs marked {what}.',
  'ovs.other_code_sub': 'This recall only covers packs with the code {what} after the barcode.',
  'ovs.demo': 'Demo: the oval on your pack', 'ovs.demo_code': 'Demo: the code on your pack',
  'ovs.btn_listed': 'One of the marks listed', 'ovs.btn_other': 'Another oval', 'ovs.btn_none': 'Oval unreadable',
  'ovs.btn_code': 'Code {code}', 'ovs.btn_other_code': 'Another code', 'ovs.btn_none_code': 'Code unreadable',
  'ovs.concerned_h': 'Concerned by the recall', 'ovs.others_h': 'Same barcode, other plants',
  'ovs.not_concerned': 'Not concerned by this notice', 'ovs.not_concerned_n': 'Not concerned by these notices',
  'ovs.others_src': 'Plants seen for this barcode in Open Food Facts.',
  'ovs.notice_mark': 'Oval given by the notice', 'ovs.quote_h': 'The official notice says',
  'ovs.why': 'One barcode, several plants: own-label products are often made by several producers. The oval on the pack tells them apart.',
  'ovs.note_h': 'Limited to one plant', 'ovs.note': 'Only packs marked {what} are concerned by this notice.',
  'ovs.or': ' or ',
  'ovs.implied': 'Same barcode, same oval: this notice gives {marks} as the health mark of the recalled product.',
  'ovs.line': 'Recalled on {date}: only packs with the oval {marks}', 'ovs.line_code': 'Recalled on {date}: only packs with the code {codes} after the barcode',
  'ovs.ask': 'Which oval is on your pack?', 'ovs.ask_code': 'Which code is after the barcode?',
  'ovs.more': 'The official notice, the plants and the lots'
};
const TO = (k, v) => I.has(k) ? T(k, v) : esc(OVS_EN[k] || k).replace(/\{(\w+)\}/g, (m, x) => !v || !(x in v) ? m
  : (v[x] && typeof v[x] === 'object' && '__html' in v[x]) ? v[x].__html : esc(typeof v[x] === 'number' ? fmt(v[x]) : v[x]));
const ovSite = c => { c = String(c || ''); let m = /^FR-(\d{2}|2A|2B)-(\d{3})-\d{3}$/.exec(c); if(m) return 'FR:' + m[1] + m[2];
  m = /^EMB-(\d{2}|2A|2B)(\d{3})/.exec(c); if(m) return 'FR:' + m[1] + m[2]; return c.replace(/-/g, ''); };
/* "FR-25-155-001" -> "FR 25.155.001 CE", "EMB-69044" -> "EMB 69044", other countries as printed parts */
const markTxt = c => { const p = String(c || '').split('-'); return p[0] === 'FR' && p.length === 4 ? `FR ${p.slice(1).join('.')} CE` : p.join(' '); };
const markList = ms => ms.map(m => `<b class="ovs-m">${esc(markTxt(m))}</b>`).join(TO('ovs.or'));
const codeList = cs => cs.map(c => `<b class="ovs-m">${esc(c)}</b>`).join(TO('ovs.or'));
let ovsCtx = null;
function ovsScope(d, code, ov){
  if(!ov) return null;
  const scoped = [], plain = [];
  const c0 = String(code).replace(/^0+/, ''), here = algList((ov.by_gtin || {})[c0]).map(String);
  algList(d.own_recalls).forEach(r => { const id = String(r.id), n = ov.notices[id];
    if(n && (n.scope_kind !== 'same_mark' || here.includes(id))) scoped.push({r, n}); else plain.push(r); });
  if(!scoped.some(s => s.n.scope_kind !== 'same_mark')) return null;   /* an implied notice alone: plain recall */
  scoped.sort((a, b) => String(b.r.date || '').localeCompare(String(a.r.date || '')));
  const kind = scoped.every(s => s.n.scope_kind === 'code_after_barcode') ? 'code' : 'oval';
  const marks = [...new Set(scoped.flatMap(s => algList(s.n.concerned_marks)))];
  const codes = [...new Set(scoped.flatMap(s => { const by = s.n.code_after_barcode_by_gtin || {};
    const k = Object.keys(by).find(g => g.replace(/^0+/, '') === c0); return k ? [by[k]] : algList(s.n.codes_after_barcode); }))];
  const msites = new Set(marks.map(ovSite));
  const others = kind === 'oval' && msites.size ? algList(d.plants).filter(p => p.code && !msites.has(ovSite(p.code))) : [];
  const names = {};
  scoped.forEach(s => algList(s.n.concerned_plants).forEach(p => { if(p && p.code) names[p.code] = p; }));
  /* the notice that limits the recall (the one with the official sentence), not a later notice that only repeats the oval */
  const main = (scoped.find(s => s.n.scope_kind !== 'same_mark') || scoped[0]).r;
  return {scoped, plain, kind, marks, codes, others, names, main};
}
/* what the notice limits the recall to, as HTML: the marks (oval notices) or the codes after the barcode */
const ovsWhat = sc => sc.kind === 'code' ? codeList(sc.codes) : markList(sc.marks);
function ovsHead(sc, st){
  const code = sc.kind === 'code', r = sc.main || sc.scoped[0].r, what = I.raw(ovsWhat(sc));
  const lead = code ? TO('ovs.only_code', {codes: what}) : TO('ovs.only', {marks: what});
  const [title, sub] = st === 'match' ? [r.date ? T('verdict.recalled', {date: I.date(r.date)}) : T('recall.tag'), TO('ovs.match_sub', {what})]
    : st === 'other' ? [TO(sc.scoped.length > 1 ? 'ovs.other_n' : 'ovs.other'), code ? TO('ovs.other_code_sub', {what}) : TO(sc.scoped.length > 1 ? 'ovs.other_sub_n' : 'ovs.other_sub', {what})]
    : st === 'none' ? [code ? TO('ovs.undetermined_code') : TO('ovs.undetermined'), code ? TO('ovs.undetermined_code_sub', {codes: what}) : TO('ovs.undetermined_sub', {marks: what})]
    : [r.date ? TO(code ? 'ovs.line_code' : 'ovs.line', {date: I.date(r.date), marks: what, codes: what}) : lead, ''];
  return `<h2 class="vd-t">${title}</h2>${sub ? `<p class="vd-s">${sub}</p>` : ''}`;
}
const OVS_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><ellipse cx="12" cy="12" rx="10" ry="7"/><path d="M9.6 10.2a2.5 2.5 0 1 1 3.3 2.4c-.6.2-.9.7-.9 1.3v.3"/><path d="M12 16.6h.01"/></svg>';
function ovsDemo(sc){
  const code = sc.kind === 'code';
  const yes = code ? sc.codes.slice(0, 2).map(c => [c, TO('ovs.btn_code', {code: c})])
    : sc.marks.length <= 2 ? sc.marks.map(m => [m, esc(markTxt(m))]) : [['*', TO('ovs.btn_listed')]];
  const b = (st, label, cls) => `<button type="button" class="ovs-b${cls ? ' ' + cls : ''}" data-ovs="${esc(st)}" aria-pressed="false">${label}</button>`;
  return `<div class="ovs-demo" role="group" aria-label="${code ? TO('ovs.ask_code') : TO('ovs.ask')}">
      <span class="ovs-dl">${code ? TO('ovs.ask_code') : TO('ovs.ask')}</span>
      <div class="ovs-bs">${yes.map(([v, l]) => b('match:' + v, l, 'y')).join('')}${b('other', code ? TO('ovs.btn_other_code') : TO('ovs.btn_other'), 'n')}${b('none', code ? TO('ovs.btn_none_code') : TO('ovs.btn_none'), 'u')}</div>
    </div>`;
}
function ovsPlant(code, p, cls, href, many){
  const tag = href ? 'a' : 'div', site = p ? plantSite(p.name, p.town) : '';
  return `<${tag} class="ovs-pl ${cls}"${href ? ` href="${href}"` : ''}>${oval(code, 'ovs-ov')}<span class="ovs-pt">${site ? `<span class="ovs-pn">${site}</span>` : ''}<span class="ovs-pc">${esc(markTxt(code))}</span>${cls === 'no' ? `<span class="ovs-nc">${TO(many ? 'ovs.not_concerned_n' : 'ovs.not_concerned')}</span>` : ''}</span></${tag}>`;
}
function ovsQuotes(sc){   /* the official sentences first, then the notices that only give the same oval */
  return [...sc.scoped].sort((x, y) => (x.n.quote ? 0 : 1) - (y.n.quote ? 0 : 1)).map(s => `<blockquote class="ovs-q${s.n.quote ? '' : ' imp'}">${s.n.quote ? `<p lang="fr">${esc(cap(s.n.quote))}</p>`
      : `<p class="ovs-imp">${TO('ovs.implied', {marks: I.raw(markList(algList(s.n.concerned_marks)))})}</p>`}
      <footer>${noticeLine(s.r)}${s.n.url || s.r.url ? `<a href="${esc(s.n.url || s.r.url)}" target="_blank" rel="noopener">${T('recall.notice')} ↗</a>` : ''}</footer></blockquote>`).join('');
}
function ovsVerdict(d, code, sc, plantLine){
  ovsCtx = sc;
  const r = sc.main || sc.scoped[0].r, lots = algList(r.lots), code_ = sc.kind === 'code';
  const shown = sc.marks.slice(0, 4), more = sc.marks.length - shown.length;
  const yes = shown.map(m => ovsPlant(m, sc.names[m], 'yes')).join('') + (more > 0 ? `<span class="ovs-more">+${fmt(more)}</span>` : '');
  const no = sc.others.map(p => ovsPlant(p.code, p, 'no', '#/plant/' + encodeURIComponent(p.code), sc.scoped.length > 1)).join('');
  /* fix2 (11/12): the plant shown under "Made at" can be one the notice leaves out: say it right under the recall line */
  const nSites = sc.kind === 'oval' && sc.others.length ? new Set([...algList(d.plants).map(p => ovSite(p.code)), ...sc.marks.map(ovSite)]).size : 0;
  const kSites = new Set(sc.marks.map(ovSite)).size;
  const multi = nSites > kSites && kSites > 0 ? `<p class="ovs-multi">${picon('xs')}<span>${kSites === 1 ? TO('ovs.plants_one', {n: nSites}) : TO('ovs.plants_k', {n: nSites, k: kSites})}</span></p>` : '';
  return `<section class="card verdict ovs" data-ovs-card>
    <div class="vd-top"><span class="vd-ic">${OVS_ICON}</span><div class="vd-hd ovs-head">${ovsHead(sc, '')}</div></div>
    ${multi}
    ${ovsDemo(sc)}
    <div class="vd-acts ovs-acts">${r.url ? `<a class="btn red sm" href="${esc(r.url)}" target="_blank" rel="noopener">${T('recall.notice')} ↗</a>` : ''}<a class="btn sm" href="#/recall/${encodeURIComponent(r.id)}">${T('verdict.open_recall')} →</a></div>
    <details class="ovs-fold"><summary>${TO('ovs.more')}</summary>
    <div class="ovs-body">
      ${sc.marks.length || no ? `<div class="ovs-plants${no ? '' : ' one'}">
        ${sc.marks.length ? `<div class="ovs-col"><div class="vd-lh">${code_ ? TO('ovs.notice_mark') : TO('ovs.concerned_h')}</div><div class="ovs-list">${yes}</div></div>` : ''}
        ${no ? `<div class="ovs-col"><div class="vd-lh">${TO('ovs.others_h')}</div><div class="ovs-list">${no}</div><p class="ovs-src">${TO('ovs.others_src')}</p></div>` : ''}
      </div>` : ''}
      <div class="ovs-quotes"><div class="vd-lh">${TO('ovs.quote_h')}${srcFr()}</div>${ovsQuotes(sc)}</div>
      ${lots.length ? `<div class="ovs-lots"><div class="vd-lh">${T('verdict.lots_h')}</div>${lotsTable(lots)}</div>` : ''}
      <p class="ovs-why">${picon('xs')}<span>${TO('ovs.why')}</span></p>
    </div></details>
    ${plantLine}
  </section>`;
}
/* a barcode with its own unrestricted recall and an oval-limited one: the red verdict stays, the limited notice is shown apart */
function ovsNotes(sc){
  return `<div class="ovs-note"><div class="vd-lh">${TO('ovs.note_h')}</div>${sc.scoped.filter(s => s.n.scope_kind !== 'same_mark').map(s => {
    const one = {kind: s.n.scope_kind === 'code_after_barcode' ? 'code' : 'oval', marks: algList(s.n.concerned_marks), codes: algList(s.n.codes_after_barcode)};
    return `<p class="ovs-nl">${noticeLine(s.r)}<span>${one.kind === 'code' ? TO('ovs.only_code', {codes: I.raw(ovsWhat(one))}) : TO('ovs.note', {what: I.raw(ovsWhat(one))})}</span></p>`; }).join('')}
    ${ovsQuotes(sc)}</div>`;
}
function verdictCard(d, code, ov, under){   /* under: the product card is the page title, the verdict an h2 */
  const sc = ovsScope(d, code, ov);
  const other = plantOtherRecalls(d);
  const plantLine0 = other > 0 ? `<p class="vd-plant">${picon('xs')}<span>${T('verdict.plant_other', {n: other})}</span>${algList(d.plant_recalls).length ? `<button type="button" class="lnkbtn" data-jump="pv-precalls">${T('verdict.plant_other_btn')}</button>` : ''}</p>` : '';
  if(sc && !sc.plain.length) return ovsVerdict(d, code, sc, plantLine0);
  ovsCtx = null;
  const own = (sc ? sc.plain : algList(d.own_recalls)).slice().sort((a, b) => String(b.date || '').localeCompare(String(a.date || '')));
  const plantLine = plantLine0;
  if(!own.length) return `<section class="card verdict ok">
      <div class="vd-top"><span class="vd-ic">${ICON_OK}</span><div><h1 class="vd-t">${T('verdict.none')}</h1><p class="vd-s">${T('verdict.none_sub')}</p></div></div>${plantLine}</section>`;
  const r = own[0], lots = algList(r.lots), today = isoDay(new Date());
  const lastLot = lots.map(l => String(l.date || '').slice(0, 10)).filter(x => /^\d{4}-\d{2}-\d{2}$/.test(x)).sort().pop() || '';
  const recent = (r.date && dayDiff(String(r.date).slice(0, 10), today) <= 60) || (lastLot && lastLot >= today);
  const sale = r.sale_from && r.sale_to ? T('why.sale_range', {from: I.raw(fdate(r.sale_from)), to: I.raw(fdate(r.sale_to))}) : r.sale_from ? T('verdict.sale_from', {from: I.raw(fdate(r.sale_from))}) : '';
  const risk = String(r.risk || '').split('|').map(x => x.trim()).filter(Boolean).join(', ');
  const earlier = own.slice(1);
  return `<section class="card verdict rec${recent ? ' now' : ''}">
    <div class="vd-top"><span class="vd-ic">${svgIcon(RECALL_PATHS, 2.1)}</span><div class="vd-hd">
      ${own.length > 1 ? `<span class="vd-tag">${T('verdict.times', {n: own.length})}</span>` : ''}
      <${under ? 'h2' : 'h1'} class="vd-t">${r.date ? T('verdict.recalled', {date: I.date(r.date)}) : T('recall.tag')}</${under ? 'h2' : 'h1'}>
      <p class="vd-s">${T('verdict.recalled_lead')}</p>
      ${!recent && lastLot ? `<p class="vd-old">${T('verdict.old', {date: I.date(lastLot)})}</p>` : ''}</div></div>
    <div class="vd-body${r.image ? '' : ' noimg'}">
      <div class="vd-main">
        <p class="vd-src">${noticeLine(r)}<span class="lks">${linkBadges(r.link)}</span></p>
        ${r.title ? `<h2 class="vd-nt">${ntitle(r)}</h2>` : ''}
        ${r.reason || sale || risk ? `<dl class="facts">
          ${r.reason ? `<dt>${T('recall.reason')}</dt><dd lang="${esc(noticeLang(r))}">${esc(cap(r.reason))}</dd>` : ''}
          ${risk && risk !== r.reason ? `<dt>${T('recall.risk')}</dt><dd lang="${esc(noticeLang(r))}">${esc(cap(risk))}</dd>` : ''}
          ${sale ? `<dt>${T('why.sale')}</dt><dd>${sale}</dd>` : ''}
        </dl>` : ''}
        ${lots.length ? `<div class="vd-lh">${T('verdict.lots_h')}</div>${lotsTable(lots)}` : `<p class="nolots">${T('why.no_lots')}</p>`}
        <div class="vd-acts">${r.url ? `<a class="btn red sm" href="${esc(r.url)}" target="_blank" rel="noopener">${T('recall.notice')} ↗</a>` : ''}<a class="btn sm" href="#/recall/${encodeURIComponent(r.id)}">${T('verdict.open_recall')} →</a></div>
      </div>
      ${r.image ? `<div class="vd-img">${pimg(r.image)}${imgCredit(r.image, r.authority, r.url)}</div>` : ''}
    </div>
    ${earlier.length ? `<div class="vd-earlier"><div class="vd-lh">${T('verdict.earlier_h')}${listSrc(earlier)}</div>${earlier.map(o => `<a class="list-item" href="${esc(o.url || OFF_URL(code))}" target="_blank" rel="noopener"><div class="d">${flag(o.country || 'FR')}${fdate(o.date)}</div><div class="t">${ntitle(o, {badge: !listLangs(earlier)})} ↗</div>${o.reason ? `<div class="r" lang="${esc(noticeLang(o))}">${esc(cap(o.reason))}</div>` : ''}</a>`).join('')}</div>` : ''}
    ${sc ? ovsNotes(sc) : ''}
    ${plantLine}
  </section>`;
}
/* fix2 (11/12): an Open Food Facts category without its language prefix ("fr:Autre fromage" -> "Autre fromage") */
const offCat = s => cap(String(s ?? '').replace(/^[a-z]{2}:\s*/, ''));
function productCard(d, code, top){
  const p = d.product, r0 = algList(d.own_recalls)[0];
  const fromNotice = !p && !!r0;
  const name = p ? (cap(p.name) || t('product.unnamed')) : fromNotice ? cap(r0.title) : t('product.unnamed');
  const brands = algList(p && p.brands), sold = algList(p && p.countries);
  const badges = p ? scoreBadges(p) : '';
  return `<section class="card pv-prod">
    <div class="pv-img">${pimg((p && p.image) || (r0 && r0.image) || '')}${p && p.image ? '' : imgCredit(r0 && r0.image, r0 && r0.authority, r0 && r0.url)}</div>
    <div class="pv-info">
      ${fromNotice ? `<div class="pv-k">${T('product.from_notice')}${srcFr()}</div>` : ''}
      <${top ? 'h1' : 'h2'} class="pv-name"${fromNotice ? ' lang="fr"' : ''}>${esc(name)}</${top ? 'h1' : 'h2'}>
      ${brands.length ? `<div class="chips">${brands.slice(0, 3).map(b => chip(b)).join('')}</div>` : ''}
      ${badges || (p ? `<p class="pv-nosc">${T('score.no_score')}</p>` : '')}
      <dl class="wfacts">
        ${p && p.category ? `<dt>${T('product.category')}</dt><dd>${esc(offCat(p.category))}</dd>` : ''}
        ${sold.length ? `<dt>${T('why.sold_in')}</dt><dd class="ctags">${sold.slice(0, 6).map(x => ctag(x)).join('')}${sold.length > 6 ? `<span class="ctag more">+${sold.length - 6}</span>` : ''}</dd>` : ''}
        <dt>${T('why.barcode')}</dt><dd class="mono">${esc(code)}</dd>
      </dl>
      ${p ? `<a class="plink" href="${OFF_URL(code)}" target="_blank" rel="noopener">${T('why.off_link')} ↗</a>` : ''}
    </div></section>`;
}
function madeAt(d, code, ov){
  const plants = algList(d.plants).filter(pl => pl.code);
  /* review 11/12 (GPT-6.3 Astra): a recall limited to another oval of this barcode: say so in this card too */
  const sc = ov ? ovsScope(d, code, ov) : null, notNamed = c => !!(sc && sc.kind === 'oval' && sc.marks.length && sc.others.some(o => o.code === c));
  const eb = `<div class="eyebrow"><i data-eb="product.made_eyebrow"></i>${T('product.made_eyebrow')}</div>`;
  if(!d.in_graph || !plants.length) return `<section class="card pv-made unknown">${eb}
      <div class="pv-mrow"><span class="oval qm" aria-hidden="true"><span class="o-n">?</span></span>
      <div class="pv-mt"><h3 class="pv-h3">${T('product.plant_unknown_h')}</h3><p>${T('product.plant_unknown')}</p>
      ${d.product ? `<a class="plink" href="${OFF_URL(code)}" target="_blank" rel="noopener">${T('product.plant_unknown_add')} ↗</a>` : ''}</div></div></section>`;
  return plants.map(pl => { const href = '#/plant/' + encodeURIComponent(pl.code);
    return `<section class="card pv-made">${eb}
      <div class="ovrow">${picon('sm')}${plantName(pl.code, pl.name, pl.town, {href, cls: 'lg'})}</div>
      ${notNamed(pl.code) ? `<p class="pv-ovnote">${TO('product.made_other', {marks: I.raw(markList(sc.marks))})}</p>` : ''}
      <div class="pv-kind">${T(pl.kind === 'packager' ? 'plant.kind_packager' : 'plant.kind_approved')}${pl.country ? ` · ${flag(pl.country)}${esc(country(pl.country))}` : ''}</div>
      <div class="pv-nums"><div class="mini"><b>${fmt(pl.products)}</b><span>${lbl(pl.products, 'products')}</span></div><div class="mini"><b>${fmt(pl.families)}</b><span>${lbl(pl.families, 'families')}</span></div><div class="mini"><b>${fmt(pl.countries)}</b><span>${lbl(pl.countries, 'countries')}</span></div><div class="mini${pl.recalls ? ' red' : ''}"><b>${fmt(pl.recalls)}</b><span>${lbl(pl.recalls, 'recalls')}</span></div></div>
      <p class="wnote">${T('why.plant_note')}</p>
      <a class="btn sm pv-go" href="${href}">${T('why.open_plant')} →</a>
    </section>`; }).join('');
}
function sisterCard(s){
  const rec = Number(s.recalls) || 0, brands = algList(s.brands).slice(0, 2);
  return `<a class="card pcard sis${rec ? ' red' : ''}" href="#/product/${encodeURIComponent(s.code)}">
    <div class="ph-wrap">${pimg(s.image)}${rec ? `<span class="st red">${T('product.sister_recalled', {n: rec})}</span>` : ''}</div>
    <div class="body"><div class="nm">${esc(cap(s.name) || t('product.unnamed'))}</div>
      <div class="chips">${brands.length ? brands.map(b => chip(b)).join('') : `<span class="chip">${T('brand.none')}</span>`}</div>
      ${scoreBadges(s)}</div></a>`;
}
function sisterSection(d){
  const sis = algList(d.sisters).filter(s => s.code);
  if(!sis.length) return '';
  const tot = Math.max(Number(d.sister_total) || 0, sis.length), main = algList(d.plants)[0];
  const FIRST = 8, id = 'sg' + Math.random().toString(36).slice(2, 7);
  if(sis.length > FIRST) setTimeout(() => { const b = document.querySelector(`[data-sismore="${id}"]`); if(b) b.addEventListener('click', () => { const g = document.getElementById(id); if(g) g.insertAdjacentHTML('beforeend', sis.slice(FIRST).map(sisterCard).join('')); b.remove(); }); });
  return `<section class="pv-sec">${pvHead(T('product.sisters_eyebrow'), T('product.sisters_h', {n: tot}), T('product.sisters_sub'))}
    ${caution(T('caution.list_strong'), T('product.caution_rest'))}
    <div class="grid g4 prods pv-sis" id="${id}">${sis.slice(0, FIRST).map(sisterCard).join('')}</div>
    <div class="more pv-more">${sis.length > FIRST ? `<button class="btn sm" type="button" data-sismore="${id}">${T('product.sisters_more', {n: sis.length - FIRST})}</button>` : ''}${main ? `<a class="btn sm" href="#/plant/${encodeURIComponent(main.code)}">${T('product.sisters_all', {n: Number(main.products) || tot + 1})} →</a>` : ''}</div>
  </section>`;
}
function allergenSection(d){
  const p = d.product;
  if(!p) return '';
  const viaPlant = whyAllergens(d.plant_allergens, p);   /* this pack + what the other products of the plant list */
  if(viaPlant) return viaPlant;
  const c = algList(p.allergens), tr = algList(p.traces);
  const info = p.has_allergen_info != null ? !!p.has_allergen_info : (c.length + tr.length > 0);
  return `<section class="card walg"><h3 class="psc-h">${T('product.alg_h')}</h3>
    ${!info ? `<p class="fnote">${T('alg.w_noinfo')}</p>` : `<div class="wpack"><span class="wpk">${T('alg.w_pack')}</span>${c.length || tr.length ? `<span class="chips">${c.map(a => algChip(a, 'c')).join('')}${tr.map(a => algChip(a, 't')).join('')}</span>` : `<span class="wpn">${T('alg.w_pack_none')}</span>`}</div>${c.length || tr.length ? algLegend() : ''}`}
  </section>`;
}
/* our own score (API: product.our_score): letter, 0..100, band, its three parts (null = no data) and the weights it uses */
const pctF = x => I.num(x, {style: 'percent', maximumFractionDigits: 0});
const srcEn = () => I.lang() === 'en' ? '' : `<span class="sp-src" title="${T('lang.src_en')}">EN</span>`;
function ourScore(o){
  if(!o || typeof o !== 'object') return '';
  const s = Number(o.score), L = String(o.letter || '').trim().toUpperCase();
  if(o.score == null || !isFinite(s) || !/^[A-E]$/.test(L)) return '';
  const parts = o.parts || {}, w = (o.method && o.method.weights) || {};
  const wt = (k, d) => isFinite(Number(w[k])) ? Number(w[k]) : d;
  const band = String(o.band || '').trim().toLowerCase().replace(/\s+/g, '_');
  const row = (k, key) => { const v = parts[k], ok = v != null && v !== '' && isFinite(Number(v));
    return `<div class="our-p"><span class="l">${T(key)}</span><span class="tr">${ok ? `<i style="width:${Math.max(2, Math.min(100, Number(v))).toFixed(0)}%"></i>` : ''}</span><b>${ok ? fmt(Math.round(Number(v))) : `<span class="nd">${T('our.nodata')}</span>`}</b></div>`; };
  return `<div class="our" role="group" aria-label="${T('our.title', {score: Math.round(s), letter: L})}">
    <div class="our-b ns-${L.toLowerCase()}"><b>${esc(L)}</b><span>${fmt(Math.round(s))}/100</span></div>
    <div class="our-m"><div class="our-h">${T('our.h')}${I.has('our.band_' + band) ? ` <span class="our-band">${T('our.band_' + band)}</span>` : ''}</div>
      <p class="our-s">${T('our.how', {n: pctF(wt('nutrition', .5)), a: pctF(wt('additives', .3)), p: pctF(wt('processing', .2))})}</p>
      <div class="our-ps">${row('nutrition', 'our.nutrition')}${row('additives', 'our.additives')}${row('processing', 'our.processing')}</div></div></div>`;
}
function scoreSection(d){
  const p = d.product || {}, sc = d.scores;
  const rows = [['nutriscore', 'score.ns_expl'], ['nova', 'score.nova_expl'], ['greenscore', 'score.gs_expl']]
    .map(([k, key]) => { const b = scoreBadges({[k]: p[k]}); return b ? `<li>${b}<span>${T(key)}</span></li>` : ''; }).join('');
  const our = ourScore(p.our_score);
  const dists = sc && typeof sc === 'object' ? [['ns', sc.nutriscore], ['nova', sc.nova], ['gs', sc.greenscore]].map(([k, l]) => scoreDist(k, l, sc.products)).join('') : '';
  if(!rows && !our && !dists) return '';
  return `<section class="card psc pv-scores"><h3 class="psc-h">${T('product.scores_h')}</h3><p class="psc-s">${T('score.sub')}</p>
    ${our}
    ${rows ? `<ul class="pv-sl">${rows}</ul>` : `<p class="pv-nosc">${T('product.scores_none')}</p>`}
    ${dists ? `<div class="pv-sd"><div class="vd-lh">${T('product.scores_plant')}</div>${dists}<div class="alg-leg dleg"><span><i class="unk"></i>${T('score.no_score')}</span></div></div>` : ''}
  </section>`;
}
/* additives: product.additives (+ additives_known: false = no ingredient list) and the plant's profile (data.plant_additives,
   or data.additives on the plant page). Each additive opens #/additive/<code>: its reasons and sources */
const RISK = ['high', 'moderate', 'limited', 'none'];
const addClass = k => { k = String(k ?? '').replace(/^\w\w:/, ''); return I.has('addc.' + k) ? t('addc.' + k) : cap(k.replace(/-/g, ' ')); };
const riskOf = r => { const i = RISK.indexOf(String(r ?? '').trim().toLowerCase()); return i < 0 ? '' : RISK[i]; };
const riskPill = r => r ? `<span class="rk rk-${r}">${T('add.risk_' + r)}</span>` : '';
const addHref = code => '#/additive/' + encodeURIComponent(String(code || ''));
function plantAdditives(pa, here){
  if(!pa || typeof pa !== 'object') return '';
  const share = Number(pa.share_risky), med = Number(pa.median_share), n = Number(pa.with_ingredient_list), k = Number(pa.with_moderate_or_high);
  const comparable = pa.comparable !== false, perc = Number(pa.percentile), avg = Number(pa.score_avg), mavg = Number(pa.median_score_avg);
  const top = algList(pa.top).filter(x => x && x.code);
  if(!(pa.share_risky != null && isFinite(share)) && !top.length) return '';
  const bar = (cls, label, v) => `<div class="bt-bar ${cls}"><span class="l">${label}</span><span class="tr"><i style="width:${Math.max(1, Math.min(100, 100 * v)).toFixed(1)}%"></i></span><b>${esc(pctF(v))}</b></div>`;
  return `<div class="add-plant${here ? ' here' : ''}">${here ? '' : `<div class="vd-lh">${T('add.plant_h')}</div>`}
    ${n > 0 && isFinite(k) ? `<p class="add-ps">${T('add.plant_count', {k, n})}</p>` : isFinite(share) ? `<p class="add-ps">${T('add.plant_sub')}</p>` : ''}
    ${isFinite(share) ? `<div class="bt-bars">${bar('same', T(here ? 'add.this_plant' : 'add.its_plant'), share)}${comparable && isFinite(med) ? bar('rnd', T('add.median_plant'), med) : ''}</div>` : ''}
    ${comparable && pa.percentile != null && isFinite(perc) && perc > 0 ? `<p class="add-ps">${T('add.plant_pct', {p: pctF(perc / 100)})}</p>` : ''}
    ${pa.score_avg != null && isFinite(avg) && isFinite(mavg) ? `<p class="add-ps">${T('add.plant_score', {avg: Math.round(avg), med: Math.round(mavg)})}</p>` : ''}
    ${top.length ? `<div class="add-top"><span class="vd-lh">${T('add.top_h')}</span><div class="chips">${top.slice(0, 8).map(x => `<a class="add-chip" href="${addHref(x.code)}">${riskOf(x.risk) ? `<i class="rkd rk-${riskOf(x.risk)}" title="${T('add.risk_' + riskOf(x.risk))}"></i>` : ''}<b>${esc(x.code)}</b> ${esc(cap(x.name || ''))}${x.products != null ? ` <small>${cnt(x.products, 'products')}</small>` : ''}</a>`).join('')}</div></div>` : ''}
  </div>`;
}
function additiveSection(d){
  const p = d.product || {}, known = p.additives_known;
  const list = Array.isArray(p.additives) ? p.additives.filter(a => a && a.code) : null;
  const plantHtml = plantAdditives(d.plant_additives, false);
  const mine = known === false || known === true || (list && list.length);
  if(!mine && !plantHtml) return '';
  const rank = a => { const r = riskOf(a.risk); return r ? RISK.indexOf(r) : 4; };
  const rows = (list || []).slice().sort((a, b) => rank(a) - rank(b)).map(a => {
    const cls = algList(a.classes).map(addClass), ns = algList(a.sources).length;
    return `<li class="add"><a class="add-row" href="${addHref(a.code)}"><span class="add-code">${esc(a.code)}</span><span class="add-nm">${esc(cap(a.name || ''))}${cls.length || ns ? `<small>${cls.map(esc).join(', ')}${cls.length && ns ? ' · ' : ''}${ns ? T('add.n_sources', {n: ns}) : ''}</small>` : ''}</span>${riskPill(riskOf(a.risk))}<span class="add-chev" aria-hidden="true">›</span></a></li>`; }).join('');
  const mineHtml = known === false ? `<p class="fnote">${T('add.unknown')}</p>`
    : list && list.length ? `<p class="psc-s">${T('add.sub', {n: list.length})}</p><ul class="add-list">${rows}</ul>`
    : mine ? `<p class="psc-s">${T('add.none')}</p>` : '';
  return `<section class="card psc pv-add"><h3 class="psc-h">${T('add.h')}</h3>
    ${mineHtml}
    ${plantHtml}
  </section>`;
}
/* ---------- one additive: #/additive/<E code>, its rating, reasons and sources ---------- */
function sourceCard(s){
  const url = /^https?:\/\//.test(String(s.url || '')) ? s.url : '';
  const meta = [s.kind ? cap(s.kind) : '', s.year || ''].filter(Boolean).map(esc).join(' · ');
  return `<article class="card av-src">${meta ? `<div class="av-sk">${meta}</div>` : ''}
    <h3 lang="en">${url ? `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(s.title || url)} ↗</a>` : esc(s.title)}</h3>
    ${s.journal || s.body ? `<p class="av-j" lang="en">${esc(s.journal || s.body)}</p>` : ''}
    ${s.finding ? `<p class="av-f" lang="en">${esc(s.finding)}</p>` : ''}</article>`;
}
async function viewAdditive(code, seq){
  setTab('');
  const c = String(code || '').trim().replace(/[^A-Za-z0-9]/g, '');
  loading(t('add.loading'));
  let j = null, st = 0;
  let nf = false;   /* 404 "additive not found" (live API) vs a route that does not exist (older API, static copy) */
  try{ const r = await fetch('/api/additive/' + encodeURIComponent(c) + '?lang=' + I.lang()); st = r.status; const body = await r.json().catch(() => null);
    if(r.ok) j = notePlants(body); else nf = st === 404 && !!body && /additive/i.test(String(body.detail || '')); }catch(e){ j = null; }
  if(seq !== routeSeq) return;
  const back = `<button type="button" class="back" data-back>← ${T('add.back')}</button>`;
  const a = j && j.data && j.data.additive;
  if(!a){ view.innerHTML = wrap(`<div class="pv">${back}<section class="card pv-off"><h1 class="pv-offh">${esc(c)}</h1><p>${T(nf ? 'add.not_found' : 'add.off')}</p></section></div>`); return; }
  const risk = riskOf(a.risk), reasons = algList(a.reasons), srcs = algList(a.sources).filter(s => s && (s.title || s.url));
  const plants = algList(a.top_plants).filter(x => x.plant), ctry = algList(a.by_country).filter(x => x.country);
  document.title = `${a.code} ${a.name || ''} · ${brandName()}`;
  view.innerHTML = wrap(`<div class="pv av">${back}
    <header class="whead av-head"><div class="eyebrow"><i data-eb="add.eyebrow"></i>${T('add.eyebrow')}</div>
      <h1><span class="av-code">${esc(a.code)}</span> ${esc(cap(a.name || ''))}</h1>
      <div class="av-tags">${riskPill(risk)}${algList(a.classes).map(k => `<span class="chip plain">${esc(addClass(k))}</span>`).join('')}</div>
      ${Number(a.products) > 0 ? `<p class="lead">${T('add.found_in', {products: I.raw(cnt(a.products, 'products')), plants: I.raw(cnt(a.plants, 'plants'))})}</p>` : ''}
    </header>
    ${reasons.length ? `<section class="card psc av-why"><h3 class="psc-h">${T('add.why_h')}${srcEn()}</h3><ul class="add-why" lang="en">${reasons.map(x => `<li>${esc(x)}</li>`).join('')}</ul></section>` : ''}
    ${srcs.length ? `<section class="pv-sec">${pvHead(T('add.sources'), T('add.n_sources', {n: srcs.length}), T('add.sources_sub'))}<div class="av-srcs">${srcs.map(sourceCard).join('')}</div></section>` : ''}
    ${plants.length ? `<section class="pv-sec">${pvHead(T('add.plants_eyebrow'), T('add.plants_h'), '')}
      <div class="card pv-rlist">${plants.map(pl => { const site = plantSite(pl.plant_name, pl.plant_town);
        return `<a class="list-item av-pl" href="#/plant/${encodeURIComponent(pl.plant)}">${oval(pl.plant)}<span class="av-pt"><span class="t">${site || esc(country(pl.country))}</span><span class="r">${cnt(pl.products, 'products')}${site && pl.country ? ` · ${flag(pl.country)}${esc(country(pl.country))}` : ''}</span></span></a>`; }).join('')}</div></section>` : ''}
    ${ctry.length ? `<section class="pv-sec">${pvHead(T('add.plants_eyebrow'), T('add.countries_h'), '')}<div class="ctags av-ctry">${ctry.map(x => ctag(x.country, ` <b>${fmt(x.products)}</b>`)).join('')}</div></section>` : ''}
    <p class="fnote av-note">${T('add.disclaimer')}</p>
    ${terminal(j.queries)}
  </div>`);
}
/* ---------- for pros: check a range of barcodes (POST /api/assortment), optionally against one recall ---------- */
const AS_DEMO = {codes: ['3760074963249', '3324440440361', '3017620422003', '3564709006031', '0206229009255'], recall: '17265'};
const AS_ORDER = ['recalled', 'same_plant', 'plant_history', 'no_notice', 'unknown'];
const asCodes = s => [...new Set((String(s || '').match(/\d{8,14}/g) || []))];
let asLast = null;   /* the last answer, so that a language switch redraws it without asking again */
function asTable(d){
  const items = algList(d.items), counts = d.counts || {}, r = d.recall;
  const act = a => AS_ORDER.includes(a) ? a : 'unknown';
  const sum = AS_ORDER.filter(a => Number(counts[a]) > 0).map(a => `<span class="as-c ac-${a}"><b>${fmt(counts[a])}</b> ${T('as.a_' + a)}</span>`).join('');
  const rows = items.map(it => { const a = act(it.action), plants = algList(it.plants), own = algList(it.own_notices), pn = algList(it.plant_notices), same = algList(it.same_plant_as_recall);
    return `<tr class="ar-${a}">
      <td class="as-act"><span class="as-a ac-${a}">${T('as.a_' + a)}</span><small>${T('as.d_' + a)}</small></td>
      <td class="as-prod"><a href="#/product/${encodeURIComponent(it.barcode)}">${esc(cap(it.name) || t('product.unnamed'))}</a>${algList(it.brands).length ? `<span class="as-br">${algList(it.brands).slice(0, 2).map(esc).join(', ')}</span>` : ''}<span class="mono as-bc">${esc(it.barcode)}</span></td>
      <td class="as-pl">${plants.map(c => `<a class="as-ov${same.includes(c) ? ' hit' : ''}" href="#/plant/${encodeURIComponent(c)}" title="${esc(codeTxt(c))}">${esc(plantShort(c))}</a>`).join('')}</td>
      <td class="as-no">${own.map(o => `<a class="as-n1" href="${esc(o.url || '#/recall/' + encodeURIComponent(o.id))}"${o.url ? ' target="_blank" rel="noopener"' : ''}><span class="mono">${fdate(o.date)}</span> <span lang="fr">${esc(cap(o.title))}</span>${o.url ? ' ↗' : ''}</a>`).join('')}
        ${pn.length ? `<a class="as-pn" href="#/plant/${encodeURIComponent(plants[0] || '')}">${T('as.plant_notices', {n: pn.length})}</a>` : ''}</td></tr>`; }).join('');
  return `${r && r.id ? `<p class="as-ctx">${T('as.against', {date: I.date(r.date)})} ${flag(r.country || 'FR')}<a href="#/recall/${encodeURIComponent(r.id)}">${ntitle(r, {badge: false})}</a>${srcOf(r)} ${algList(r.plants).map(c => `<span class="as-ov hit" title="${esc(codeTxt(c))}">${esc(plantShort(c))}</span>`).join(' ')}</p>` : ''}
    <div class="as-sum">${sum}</div>
    <div class="as-wrap"><table class="as-tab"><thead><tr><th>${T('as.th_action')}</th><th>${T('as.th_product')}</th><th>${T('as.th_plant')}</th><th>${T('as.th_notices')}</th></tr></thead><tbody>${rows}</tbody></table></div>
    <div class="more"><button type="button" class="btn sm" data-ascsv>${T('as.csv_out')}</button></div>`;
}
function asCsv(d){
  const q = v => { const s = String(v ?? ''); return /[",;\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
  const lines = [['barcode', 'name', 'brands', 'action', 'plants', 'own_notices', 'plant_notices'].join(',')].concat(algList(d.items).map(it =>
    [it.barcode, it.name || '', algList(it.brands).join(' | '), it.action, algList(it.plants).join(' | '), algList(it.own_notices).map(o => o.id).join(' | '), algList(it.plant_notices).length].map(q).join(',')));
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob(['\ufeff' + lines.join('\n') + '\n'], {type: 'text/csv;charset=utf-8'}));
  a.download = 'range-check.csv';
  document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 0);
}
async function viewAssortment(qs){
  setTab('');
  const q = new URLSearchParams(qs || ''), rid0 = (q.get('recall') || '').replace(/\D/g, '');
  view.innerHTML = wrap(`<div class="pv as">
    <header class="whead"><div class="eyebrow"><i data-eb="as.eyebrow"></i>${T('as.eyebrow')}</div><h1>${T('as.title')}</h1><p class="lead">${T('as.lead')}</p></header>
    <form class="card as-form" id="asform" novalidate autocomplete="off">
      <label class="vd-lh" for="as-codes">${T('as.codes_label')}</label>
      <textarea id="as-codes" rows="6" spellcheck="false" inputmode="numeric" placeholder="3760074963249&#10;3017620422003"></textarea>
      <div class="as-row"><label class="btn sm as-file">${T('as.csv')}<input type="file" id="as-file" accept=".csv,.txt,text/csv,text/plain"></label>
        <button type="button" class="lnkbtn" id="as-demo">${T('as.demo')}</button><span class="as-n" id="as-n" aria-live="polite"></span></div>
      <label class="vd-lh" for="as-rid">${T('as.recall_label')}</label>
      <input id="as-rid" class="as-rid" inputmode="numeric" maxlength="8" value="${esc(rid0)}">
      <p class="as-hint">${T('as.recall_hint')}</p>
      <div class="as-acts"><button class="btn primary" type="submit">${T('as.go')}</button></div>
      <p class="scan-err" id="as-err" role="alert"></p>
    </form>
    <div id="as-out" class="as-out"></div>
  </div>`);
  const ta = $('#as-codes'), rid = $('#as-rid'), nEl = $('#as-n'), err = $('#as-err'), out = $('#as-out');
  const count = () => { const n = asCodes(ta.value).length; nEl.textContent = n ? t('as.count', {n}) : ''; };
  if(asLast){ ta.value = asLast.codes.join('\n'); if(!rid0) rid.value = asLast.rid || ''; count(); out.innerHTML = asTable(asLast.data) + terminal(asLast.queries); }
  ta.addEventListener('input', count);
  $('#as-demo').addEventListener('click', () => { ta.value = AS_DEMO.codes.join('\n'); rid.value = AS_DEMO.recall; count(); err.textContent = ''; });
  $('#as-file').addEventListener('change', e => { const f = e.target.files && e.target.files[0]; if(!f) return;
    f.text().then(s => { const c = asCodes(s); ta.value = c.join('\n'); count(); err.textContent = ''; }).catch(() => {}); e.target.value = ''; });
  $('#asform').addEventListener('submit', async e => {
    e.preventDefault();
    let codes = asCodes(ta.value);
    err.textContent = '';
    if(!codes.length){ err.textContent = t('as.none'); return; }
    if(codes.length > 500){ codes = codes.slice(0, 500); err.textContent = t('as.too_many'); }
    const body = {barcodes: codes}; const r0 = rid.value.replace(/\D/g, ''); if(r0) body.recall_id = r0;
    out.innerHTML = `<div class="loading"><i></i>${T('as.loading')}</div>`;
    let j = null, st = 0;
    try{ const r = await fetch('/api/assortment', {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify(body)}); st = r.status; if(r.ok) j = notePlants(await r.json()); }catch(e2){ j = null; }
    if(!document.body.contains(out)) return;
    if(!j || !j.data || !Array.isArray(j.data.items)){ out.innerHTML = `<p class="fnote">${T(st === 404 || st === 405 || st === 501 ? 'as.off' : 'as.fail')}</p>`; return; }
    asLast = {codes, rid: r0, data: j.data, queries: j.queries};
    out.innerHTML = asTable(j.data) + terminal(j.queries);
    out.scrollIntoView({behavior: REDUCED ? 'auto' : 'smooth', block: 'start'});
  });
  out.addEventListener('click', e => { if(e.target.closest('[data-ascsv]') && asLast) asCsv(asLast.data); });
}
const goBrand = el => { const k = el && el.dataset.brand; if(k){ const h = brandHref(k); if(location.hash !== h) location.hash = h; } };
document.addEventListener('click', e => {
  const el = e.target.closest && e.target.closest('[data-brand]');
  if(!el) return;
  e.preventDefault(); e.stopPropagation(); goBrand(el);
});
document.addEventListener('keydown', e => {
  if(e.key !== 'Enter' && e.key !== ' ') return;
  const el = e.target.closest && e.target.closest('[data-brand]');
  if(!el || el.tagName === 'A') return;
  e.preventDefault(); goBrand(el);
});
document.addEventListener('click', e => {
  const b = e.target.closest && e.target.closest('[data-back]');
  if(!b) return;
  e.preventDefault();
  if(history.length > 1) history.back(); else location.hash = '#/recalls';
});
/* notices whose pack photo suggests this product (LIKELY_PRODUCT): a lead, kept apart from its own recalls */
function likelyNotices(d){
  const list = algList(d.likely_recalls).filter(r => r.id);
  if(!list.length) return '';
  return `<section class="pv-sec" id="pv-likely">${pvHead(T('likely.eyebrow'), T('likely.h'), T('likely.sub'))}
    <div class="card pv-rlist">${list.map(r => `<a class="list-item" href="#/recall/${encodeURIComponent(r.id)}"><div class="d">${noticeLine(r)}<span class="lks">${linkBadges('likely_product')}</span></div><div class="t">${ntitle(r)}</div></a>`).join('')}</div></section>`;
}
function plantRecallSection(d){
  const list = algList(d.plant_recalls).filter(r => r.id);
  if(!list.length) return '';
  const main = algList(d.plants)[0];
  return `<section class="pv-sec" id="pv-precalls">${pvHead(T('precall.eyebrow'), T('precall.h'), T('precall.sub', {n: plantOtherRecalls(d)}), true)}
    <div class="card pv-rlist">${list.map(r => `<a class="list-item" href="#/recall/${encodeURIComponent(r.id)}"><div class="d">${flag(r.country || 'FR')}${fdate(r.date)}${r.brand ? ` · ${esc(cap(r.brand))}` : ''}</div><div class="t">${ntitle(r, {fallback: t('plant.recall_fallback')})}</div>${r.reason ? `<div class="r" lang="${esc(noticeLang(r))}">${esc(cap(r.reason))}</div>` : ''}</a>`).join('')}</div>
    ${main ? `<div class="more"><a class="btn sm" href="#/plant/${encodeURIComponent(main.code)}">${T('precall.all')} →</a></div>` : ''}
  </section>`;
}
const pvSearch = () => `<form class="pv-search" data-pvsearch role="search" autocomplete="off"><label class="vd-lh" for="pv-q">${T('product.search_label')}</label><div class="pv-srow"><input id="pv-q" type="search" placeholder="${T('search.placeholder')}"><button class="btn primary sm" type="submit">${T('product.search_go')}</button></div></form>`;
const scanAgain = cls => `<button type="button" class="btn ${cls || ''}" data-scan="camera">${ICON_SCAN}<span>${T('product.scan_another')}</span></button>`;
function viewProductSoft(kind, c){
  /* kind: bad (not a barcode), off (no product route on this API), unknown (nobody knows this barcode: notFoundCard) */
  if(kind === 'bad') return `<section class="card pv-off"><h1 class="pv-offh">${T('product.bad_h')}</h1><p>${T('product.bad_code')}</p>
      <div class="pv-offacts">${scanAgain('primary sm')}<button type="button" class="btn sm" data-scan="type">${T('scan.type')}</button></div></section>`;
  if(kind === 'off') return `<section class="card pv-off"><div class="eyebrow"><i data-eb="product.eyebrow"></i>${T('product.eyebrow', {code: c})}</div><h1 class="pv-offh">${T('product.api_off_h')}</h1><p>${T('product.api_off')}</p>
      ${pvSearch()}
      <div class="pv-offacts"><a class="btn sm" href="${OFF_URL(c)}" target="_blank" rel="noopener">${T('why.off_link')} ↗</a>${scanAgain('sm')}</div></section>`;
  return notFoundCard(c);
}
/* a barcode nobody knows (no product, no recall): say it plainly, what was checked, and the two ways out */
function notFoundCard(c){
  const g = c.length === 12 ? '0' + c : c;   /* GS1 prefixes that never name a retail product: shop-internal codes, books and press */
  const kind = g.length === 13 && /^(2|02|04)/.test(g) ? 'product.nf_internal' : g.length === 13 && /^97[789]/.test(g) ? 'product.nf_book' : 'product.nf_hint';
  return `<section class="card pv-off pv-nf"><div class="eyebrow"><i data-eb="product.eyebrow"></i>${T('product.eyebrow', {code: c})}</div>
      <h1 class="pv-offh">${T('product.nf_h')}</h1>
      <p class="nf-lead">${T('product.nf_lead')}</p>
      <ul class="nf-checks">
        <li><span class="nf-ic ok">${ICON_OK}</span><span class="nf-k">${T('product.nf_recalls')}</span><b>${T('product.nf_none')}</b></li>
        <li><span class="nf-ic" aria-hidden="true">?</span><span class="nf-k">${T('product.nf_off')}</span><b>${T('product.nf_unknown')}</b></li>
      </ul>
      <p>${T(kind)}</p>
      <div class="pv-offacts"><button type="button" class="btn primary sm" data-scan="camera">${ICON_SCAN}<span>${T('product.nf_again')}</span></button><a class="btn sm" href="${OFF_ADD(c)}" target="_blank" rel="noopener">${T('product.nf_add')} ↗</a></div>
      ${pvSearch()}</section>`;
}
async function viewProduct(code, seq){
  setTab('');
  const c = String(code || '').replace(/[\s.-]/g, '');
  if(!/^\d{6,14}$/.test(c) || /^0+$/.test(c)){ view.innerHTML = wrap(`<div class="pv">${viewProductSoft('bad', c)}</div>`); return; }
  loading(t('product.loading'));
  const ovP = ovsLoad();   /* notices limited to one oval (static file, loaded once, in parallel) */
  const key = c + '|' + I.lang();   /* additive names come in the active language */
  let j = prodCache.get(key) || null, off = false, bad = false;
  if(!j){
    try{
      const r = await fetch('/api/product/' + c + '?lang=' + encodeURIComponent(I.lang()));
      if(r.ok) j = notePlants(await r.json()); else if(r.status === 400) bad = true; else off = true;
    }catch(e){ off = true; }
    if(seq !== routeSeq) return;
    if(j && j.data && typeof j.data === 'object'){ prodCache.set(key, j); if(prodCache.size > 30) prodCache.delete(prodCache.keys().next().value); }
    else if(!bad) off = true;
  }
  if(bad){ view.innerHTML = wrap(`<div class="pv">${viewProductSoft('bad', c)}</div>`); return; }
  if(off){ view.innerHTML = wrap(`<div class="pv">${viewProductSoft('off', c)}</div>`); return; }
  const ov = await ovP;
  if(seq !== routeSeq) return;
  const d = j.data, p = d.product, own = algList(d.own_recalls);
  const unknown = !p && !own.length;
  const name = p && p.name ? cap(p.name) : own[0] && own[0].title ? cap(own[0].title) : unknown ? t('product.nf_h') : c;
  document.title = `${name} · ${brandName()}`;
  const api = `<p class="pv-api">${T('product.api_line')} <a class="mono" href="/api/product/${c}" target="_blank" rel="noopener">/api/product/${c}</a></p>`;
  if(unknown){ view.innerHTML = wrap(`<div class="pv">${notFoundCard(c)}${api}${terminal(j.queries)}</div>`); return; }
  const idFirst = !!own.length;   /* a recalled barcode: the product first (photo, name, brand, scores), the recall right under it */
  view.innerHTML = wrap(`<div class="pv">
    ${idFirst ? `<div class="pv-two pv-top pv-idtop"><div class="pv-col">${productCard(d, c, true)}${verdictCard(d, c, ov, true)}</div><div class="pv-col">${madeAt(d, c, ov)}</div></div>
    ${likelyNotices(d)}` : `${verdictCard(d, c, ov)}
    ${likelyNotices(d)}
    <div class="pv-two pv-top">${productCard(d, c)}${madeAt(d, c, ov)}</div>`}
    ${sisterSection(d)}
    ${pvTwo(allergenSection(d), scoreSection(d))}
    ${additiveSection(d)}
    ${plantRecallSection(d)}
    <div class="pv-end">${scanAgain('primary')}</div>
    ${api}
    ${terminal(j.queries)}
  </div>`);
}
view.addEventListener('click', e => {
  const la = e.target.closest && e.target.closest('[data-lotsall]');
  if(la){ const w = la.previousElementSibling; if(w) w.classList.remove('cut'); la.remove(); return; }
  const b = e.target.closest && e.target.closest('[data-jump]');
  if(!b) return;
  const el = document.getElementById(b.dataset.jump);
  if(el){ e.preventDefault(); el.scrollIntoView({behavior: REDUCED ? 'auto' : 'smooth', block: 'start'}); }
});
/* demo switch of the one-plant verdict: the oval read on the pack (the concerned one, another one, unreadable) changes the answer */
view.addEventListener('click', e => {
  const b = e.target.closest && e.target.closest('[data-ovs]');
  const card = b && b.closest('[data-ovs-card]');
  if(!card || !ovsCtx) return;
  const on = b.getAttribute('aria-pressed') !== 'true';
  const st = on ? String(b.dataset.ovs).split(':')[0] : '';
  card.querySelectorAll('[data-ovs]').forEach(x => x.setAttribute('aria-pressed', String(on && x === b)));
  card.classList.remove('is-match', 'is-other', 'is-none');
  if(st) card.classList.add('is-' + st);
  const h = card.querySelector('.ovs-head');
  if(h) h.innerHTML = ovsHead(ovsCtx, st);
});
view.addEventListener('submit', e => {
  const f = e.target.closest && e.target.closest('form[data-pvsearch]');
  if(!f) return;
  e.preventDefault();
  const q = String((f.querySelector('input') || {}).value || '').trim();
  if(q.length > 1) location.hash = '#/search/' + encodeURIComponent(q);
});

/* ---------- brand pages: #/brand/<key> one brand family or supermarket own label, #/brands the ranking ---------- */
/* Answer of /api/brand/<key>: the family, its recall record (rate per 1,000 products sold in France against the brand
   families closest in size, with the method), its plants (names first), the other families made in those plants, its score
   profile, a sample of products and its recall notices. Without the route (older API, static copy): a soft message. */
const brandCache = new Map();
const rate1 = x => I.num(Number(x) || 0, {maximumFractionDigits: 1});
const rate2 = x => I.num(Number(x) || 0, {maximumFractionDigits: 2});
const roleOf = name => famType(name) === 'retail' ? 'retail' : 'brand';
const GRADES = ['more', 'fewer', 'typical', 'small', 'variant'];
const recGrade = r => GRADES.includes(r && r.grade) ? r.grade : 'small';
const gradePill = g => g === 'small' || g === 'variant' ? '' : `<span class="gpill g-${g}">${T('rec.s_' + g)}</span>`;
/* incidents: the notices of a brand counted once per incident (same plant or same cause, at most 7 days apart), precomputed
   in static/data/brand-episodes.json: key -> [notices, incidents, products listed, notices of the biggest, its first day, its cause] */
let brandEpP = null;
const brandEpisodes = () => brandEpP || (brandEpP = fetch('/static/data/brand-episodes.json?v=1').then(r => r.ok ? r.json() : null).then(j => (j && j.brands) || {}).catch(() => ({})));
const epOf = (eps, key) => { const e = eps && eps[key]; return Array.isArray(e) && Number(e[1]) > 0 && Number(e[1]) < Number(e[0]) ? e : null; };
/* the record counted by incident, against the same 40 brand families closest in size, precomputed in
   static/data/brand-incidents.json (scripts/brand_incidents.py): key -> [name, products sold in France, notices, incidents,
   incidents per 1,000, grade, percentile, peer median, p25, p75, peers, peer size min, max, name variant, peers strictly lower].
   Used only when it agrees with the live record (same size, same notices); otherwise the page keeps the notices. */
let brandIncP = null, brandIncD = null;
const brandIncidents = () => brandIncP || (brandIncP = fetch('/static/data/brand-incidents.json?v=1').then(r => r.ok ? r.json() : null).then(j => (brandIncD = (j && j.brands) || {})).catch(() => (brandIncD = {})));
const incOf = (inc, key, products, notices) => { const v = inc && inc[key]; return Array.isArray(v) && Number(v[1]) === Number(products) && Number(v[2]) === Number(notices) && GRADES.includes(v[5]) ? v : null; };
const incGrade = g => { const v = brandIncD && brandIncD[g.key]; return Array.isArray(v) && GRADES.includes(v[5]) ? v[5] : g.grade; };
const EP_HZ = {'chemical:eto': 'eto', 'micro:listeria': 'listeria', 'micro:salmonella': 'salmonella', 'micro:e_coli': 'e_coli', foreign_body: 'foreign_body', chemical: 'chemical'};
const epHz = c => EP_HZ[c] || (String(c || '').startsWith('allergen') ? 'allergen' : '');
function epBig(e){
  if(!e || !(Number(e[3]) >= 3)) return '';   /* only an incident that really grouped notices */
  const hz = epHz(e[5]);
  return `<p class="rec-l rec-ep">${T(hz ? 'rec.ep_big_hz' : 'rec.ep_big', {notices: I.raw(cnt(e[3], 'notices')), date: fdate(e[4]), hz: hz ? t('hz.' + hz) : ''})}</p>`;
}
/* the record's method, as a list: shared by the brand page and the ranking */
function recMethod(m, rec, inc){
  if(!m || typeof m !== 'object') return '';
  const per = m.period || {};
  const items = [
    per.from && per.to ? T('rec.m_period', {from: I.date(per.from), to: I.date(per.to), n: m.notices || 0}) : '',
    rec ? T('rec.m_link', {b: rec.by_barcode || 0, n: rec.by_name || 0, t: rec.recalls || 0}) : T('rec.m_link_short'),
    T('rec.m_size'),
    T('rec.m_peers', {n: m.peers || 40, min: m.min_size || 50}),
    T(inc ? 'rec.m_grade_inc' : 'rec.m_grade'),
    T('rec.m_ep'),
    T('rec.m_limits')].filter(Boolean);
  return `<ul class="rec-m">${items.map(x => `<li>${x}</li>`).join('')}</ul>`;
}
function recordCard(rec, fam, ep, ir){
  if(!rec || typeof rec !== 'object') return '';
  /* ir: the same record counted by incident (brand-incidents.json), when it agrees with the live one: grade and comparison follow it */
  if(ir && (ir[5] === 'variant' || rec.grade === 'variant' || recGrade(rec) === 'small')) ir = null;
  const g = ir ? ir[5] : recGrade(rec), m = rec.method || {}, name = fam.name;
  const per = m.period || {};
  const head = `<div class="eyebrow"><i class="${g === 'more' ? 'rec' : ''}"></i>${T('rec.eyebrow')}</div>`;
  const how = `<p class="rec-cav">${T('rec.caveat')}${m && m.period ? ' ' + T('rec.period', {from: fdate(m.period.from), to: fdate(m.period.to)}) : ''}</p><details class="rec-how"><summary>${T('rec.how')}</summary>${recMethod(m, rec, !!ir)}</details>`;
  /* the incidents behind the notices, when the precomputed file has this brand with the same number of notices */
  const e = ep && Number(ep[0]) === Number(rec.recalls) ? ep : null;
  const counts = Number(rec.recalls) > 0 ? T(e ? 'rec.counts_ep' : 'rec.counts', {recalls: I.raw(cnt(rec.recalls, 'notices')), incidents: e ? I.raw(cnt(e[1], 'incidents')) : '', products: I.raw(cnt(rec.products_fr, 'products'))})
    : T('rec.none', {date: per.from ? I.date(per.from) : '2021', products: I.raw(cnt(rec.products_fr, 'products'))});
  if(g === 'variant' && rec.variant_of) return `<section class="card rcd g-variant">${head}
      <h2 class="rec-g">${T('rec.g_variant', {name: rec.variant_of.name})}</h2>
      <p class="rec-c">${T('rec.variant', {name: rec.variant_of.name})}</p>
      <div class="rec-acts"><a class="btn sm" href="${brandHref(rec.variant_of.key)}">${T('bp.open', {name: rec.variant_of.name})} →</a></div>${how}</section>`;
  if(g === 'small') return `<section class="card rcd g-small">${head}
      <h2 class="rec-g">${T('rec.g_small')}</h2>
      <p class="rec-c">${T('rec.small', {products: I.raw(cnt(rec.products_fr, 'products')), min: m.min_size || 50})} ${Number(rec.recalls) > 0 ? T('rec.small_n', {recalls: I.raw(cnt(rec.recalls, 'notices'))}) : ''}</p>${epBig(e)}${how}</section>`;
  if(ir){
    /* the number in big is the incidents; the notices (one per product) and their rate come second */
    const ni = Number(ir[3]) || 0, nn = Number(rec.recalls) || 0, iv = Number(ir[4]) || 0, imed = Number(ir[7]) || 0, np = Number(ir[10]) || 40, low = Number(ir[14]) || 0;
    const isc = Math.max(iv, imed, Number(ir[9]) || 0, 1) * 1.08;
    const ibar = (cls, label, x) => `<div class="bt-bar ${cls}"><span class="l">${label}</span><span class="tr"><i style="width:${Math.max(x > 0 ? 1.5 : 0, Math.min(100, 100 * x / isc)).toFixed(1)}%"></i></span><b>${esc(rate1(x))}</b></div>`;
    const line = nn > ni ? T('rec.inc_notices', {recalls: I.raw(cnt(nn, 'notices')), rate: rate1(rec.rate), products: I.raw(cnt(rec.products_fr, 'products'))})
      : nn ? T('rec.counts', {recalls: I.raw(cnt(nn, 'notices')), products: I.raw(cnt(rec.products_fr, 'products'))}) : T('rec.none', {date: per.from ? I.date(per.from) : '2021', products: I.raw(cnt(rec.products_fr, 'products'))});
    /* "higher than k of the n": only above the median, counted strictly (ties are not "higher") */
    const cmpl = iv > imed && low > 0 ? T(low >= np ? 'rec.inc_top' : 'rec.inc_pct', {k: low, n: np, min: fmt(ir[11]), max: fmt(ir[12])}) : '';
    return `<section class="card rcd g-${g}">
    <div class="rec-top">
      <div class="rec-main">${head}
        <h2 class="rec-g">${T('rec.g_' + g)}</h2>
        <p class="rec-n"><b>${fmt(ni)}</b><span>${esc(t('lbl.incidents', {n: ni}))}</span></p>
        <p class="rec-c">${line}</p>${epBig(e)}
      </div>
      <div class="rec-cmp"><p class="rec-l rec-bh">${T('rec.inc_bars')}</p>
        <div class="bt-bars">${ibar('rme', esc(name), iv)}${ibar('rmed', T('rec.bar_median', {n: np}), imed)}</div>
        <p class="rec-l">${T('rec.range', {lo: rate1(ir[8]), hi: rate1(ir[9])})}</p>
        ${cmpl ? `<p class="rec-l">${cmpl}</p>` : ''}
      </div>
    </div>${how}</section>`;
  }
  const v = Number(rec.rate) || 0, med = Number(rec.peer_median) || 0, p75 = Number(rec.peer_p75) || 0;
  const scale = Math.max(v, med, p75, 1) * 1.08;
  const bar = (cls, label, x) => `<div class="bt-bar ${cls}"><span class="l">${label}</span><span class="tr"><i style="width:${Math.max(x > 0 ? 1.5 : 0, Math.min(100, 100 * x / scale)).toFixed(1)}%"></i></span><b>${esc(rate1(x))}</b></div>`;
  /* fallback (notices): no "higher than 100%" (mid-rank percentile, it reads as a superlative the notices do not carry) */
  const pct = rec.percentile != null && Number(rec.percentile) < 0.995 ? I.num(Number(rec.percentile), {style: 'percent', maximumFractionDigits: 0}) : '';
  return `<section class="card rcd g-${g}">
    <div class="rec-top">
      <div class="rec-main">${head}
        <h2 class="rec-g">${T('rec.g_' + g)}</h2>
        <p class="rec-n"><b>${esc(rate1(v))}</b><span>${T('rec.rate_l')}</span></p>
        <p class="rec-c">${counts}</p>${epBig(e)}
      </div>
      <div class="rec-cmp">
        <div class="bt-bars">${bar('rme', esc(name), v)}${bar('rmed', T('rec.bar_median', {n: rec.peers || 40}), med)}</div>
        <p class="rec-l">${T('rec.range', {lo: rate1(rec.peer_p25), hi: rate1(rec.peer_p75)})}</p>
        ${pct ? `<p class="rec-l">${T('rec.pct', {p: pct, n: rec.peers || 40, min: fmt(rec.peer_size_min), max: fmt(rec.peer_size_max)})}</p>` : ''}
        ${rec.per_plant != null ? `<p class="rec-l">${T('rec.per_plant', {v: rate2(rec.per_plant), m: rate2(rec.peer_median_per_plant), plants: I.raw(cnt(rec.plants_fr, 'plants'))})}</p>` : ''}
      </div>
    </div>${how}</section>`;
}
/* one plant in the brand's list: name first, its products of this brand and the notices tied to it */
const bplRow = p => `<a class="bpl" href="#/plant/${encodeURIComponent(p.code)}">${plantName(p.code, p.name, p.town, {cls: 'sm'})}
  <span class="bpl-n">${cnt(p.products, 'products')}${p.recalls_here ? ` · <span class="rc">${cnt(p.recalls_here, 'recalls')}</span>` : ''}${p.country ? ` · ${flag(p.country)}${esc(country(p.country))}` : ''}</span></a>`;
const partnerCard = g => `<a class="card bpc ${famType(g.name)}" href="${brandHref(g.key)}">${flogo(g.name)}<span class="bpc-t"><b>${esc(g.name)}</b>
  <small>${T('bp.shared', {n: Number(g.shared) || 0})} · ${cnt(g.products, 'products')}</small></span>${gradePill(incGrade(g))}</a>`;
const bRecallRow = r => `<a class="list-item brec" href="#/recall/${encodeURIComponent(r.id)}"><div class="d">${fdate(r.date)} · <span class="via">${T('bp.via_' + (['barcode', 'name', 'both'].includes(r.via) ? r.via : 'name'))}</span>${srcFr()}</div>
  <div class="t" lang="fr">${esc(r.title || t('plant.recall_fallback'))}</div>${r.reason ? `<div class="r" lang="fr">${esc(cap(r.reason))}</div>` : ''}
  ${algList(r.plants).length ? `<div class="brec-pl">${picon('xs')}<span>${algList(r.plants).slice(0, 2).map(c => esc(plantShort(c))).join(', ')}</span></div>` : ''}</a>`;
/* show the first n rows, the rest behind a button */
function moreList(rows, first, cls, btnKey, render){
  const id = 'ml' + Math.random().toString(36).slice(2, 7);
  if(rows.length > first) setTimeout(() => { const b = document.querySelector(`[data-mlmore="${id}"]`); if(b) b.addEventListener('click', () => { const g = document.getElementById(id); if(g) g.insertAdjacentHTML('beforeend', rows.slice(first).map(render).join('')); b.parentNode.remove(); }); });
  return `<div class="${cls}" id="${id}">${rows.slice(0, first).map(render).join('')}</div>${rows.length > first ? `<div class="more"><button class="btn sm" type="button" data-mlmore="${id}">${T(btnKey, {n: rows.length})}</button></div>` : ''}`;
}
function profileCard(pr){
  if(!pr || typeof pr !== 'object') return '';
  const dists = [['ns', pr.nutriscore], ['nova', pr.nova], ['gs', pr.greenscore]].map(([k, l]) => scoreDist(k, l, pr.products)).join('');
  const all = pr.all_products || {};
  const pc = x => I.num(Number(x), {style: 'percent', maximumFractionDigits: 0});
  const row = (label, v, ref, fmtv) => v == null || !isFinite(Number(v)) ? '' : `<div class="bpf"><span class="l">${label}</span><b>${esc(fmtv(v))}</b><small>${ref != null && isFinite(Number(ref)) ? T('bp.prof_all', {v: fmtv(ref)}) : ''}</small></div>`;
  const rows = row(T('bp.prof_ns_ab'), pr.share_ns_ab, all.share_ns_ab, pc) + row(T('bp.prof_nova4'), pr.share_nova4, all.share_nova4, pc)
    + row(T('bp.prof_risky'), pr.share_risky, all.share_risky, pc) + row(T('bp.prof_score'), pr.score_avg, all.score_avg, x => `${fmt(Math.round(Number(x)))}/100`);
  if(!dists && !rows) return '';
  return `<div class="pscores${dists && rows ? '' : ' one'}">
    ${dists ? `<section class="card psc"><h3 class="psc-h">${T('bp.profile_h')}</h3><p class="psc-s">${T('bp.profile_sub', {products: I.raw(cnt(pr.products, 'products'))})}</p>${dists}<div class="alg-leg dleg"><span><i class="unk"></i>${T('score.no_score')}</span></div></section>` : ''}
    ${rows ? `<section class="card psc bprof"><h3 class="psc-h">${T('bp.vs_h')}</h3><p class="psc-s">${T('bp.vs_sub')}</p>${rows}</section>` : ''}</div>`;
}
/* elsewhere in Europe: notices of the other authorities that name this brand family or list one of its barcodes.
   Listed apart: they never enter the rate above (the record is about the French market) */
const euBrandRow = r => `<a class="list-item brec eurow" href="#/recall/${encodeURIComponent(r.id)}"><div class="d">${noticeLine(r)}<span class="lks">${r.via === 'barcode' || r.via === 'both' ? linkBadges('barcode') : ''}${r.via === 'name' || r.via === 'both' ? `<span class="lk lk-bn" title="${T('link.brand_name_t')}">${T('bp.eu_via_name')}</span>` : ''}</span></div>
  <div class="t">${ntitle(r)}</div></a>`;
function europeSection(d, f){
  const eu = algList(d.europe).filter(r => r.id);
  if(!eu.length) return '';
  const cs = algList(d.europe_countries).filter(c => c.code);
  return `<section class="pv-sec bp-eu" id="bp-eu"><div class="shead" style="padding-top:34px"><div><div class="eyebrow"><i class="rec"></i>${T('bp.eu_eyebrow')}</div>
    <h2>${T('bp.eu_h', {n: Number(d.europe_total) || eu.length, name: f.name})}</h2><p>${T('bp.eu_sub')}</p></div></div>
    <div class="cchips static">${cs.map(c => `<span class="cchip">${flag(c.code)}<span>${esc(country(c.code))}</span><b>${fmt(c.n)}</b></span>`).join('')}</div>
    <div class="card pv-rlist">${moreList(eu, 8, 'brecs', 'list.all_recalls', euBrandRow)}</div></section>`;
}
async function viewBrand(key, seq){
  setTab('brands');
  const k = String(key || '').trim();
  loading(t('bp.loading'));
  let j = brandCache.get(k) || null, st = 0;
  if(!j){
    /* 404 "brand family not found" (live API) vs a route that does not exist (older API, static copy) */
    try{ const r = await fetch('/api/brand/' + encodeURIComponent(k) + '?lang=' + encodeURIComponent(I.lang())); const body = await r.json().catch(() => null); st = r.ok ? 200 : r.status === 404 && body && /brand family/i.test(String(body.detail || '')) ? 404 : r.status; if(r.ok) j = notePlants(body); }catch(e){ j = null; }
    if(seq !== routeSeq) return;
    if(j && j.data && j.data.family){ brandCache.set(k, j); if(brandCache.size > 30) brandCache.delete(brandCache.keys().next().value); }
  }
  const back = `<button type="button" class="back" data-back>← ${T('bp.back')}</button>`;
  if(!j || !j.data || !j.data.family){ view.innerHTML = wrap(`${back}<div class="empty">${T(st === 404 ? 'bp.not_found' : 'bp.off')}</div><p><a class="lnkbtn" href="#/brands">${T('brands.link')} →</a></p>`); return; }
  const [eps, inc] = await Promise.all([brandEpisodes(), brandIncidents()]);
  if(seq !== routeSeq) return;
  const d = j.data, f = d.family, ft = famType(f.name), role = roleOf(f.name);
  const plants = algList(d.plants).filter(p => p.code), recs = algList(d.recalls).filter(r => r.id), partners = algList(d.partners).filter(g => g.key);
  document.title = `${f.name} · ${brandName()}`;
  const lg = logoUrl(f.name), ini = esc((String(f.name || '?').trim()[0] || '?').toUpperCase());
  const subs = algList(f.brands).filter(b => b.name && norm(b.name) !== norm(f.name)).slice(0, 8);
  const own = partners.filter(g => famType(g.name) === 'retail').slice(0, 3).map(g => g.name);
  view.innerHTML = wrap(`${back}
    <header class="bhead">
      <span class="bbub ${ft}">${lg ? `<img src="${esc(lg)}" alt="" onerror="this.outerHTML='<b>${ini}</b>'">` : `<b>${ini}</b>`}</span>
      <div class="bh-t"><div class="eyebrow"><i></i>${T(role === 'retail' ? 'bp.role_retail' : 'bp.role_brand')} · ${cnt(f.products, 'products')} · ${cnt(d.plants_total, 'plants')}</div>
        <h1>${esc(f.name)}</h1>
        ${subs.length ? `<p class="bh-also"><span>${T('bp.also_as')}</span> ${subs.map(b => `<span class="chip plain">${esc(b.name)}</span>`).join(' ')}</p>` : ''}
      </div>
    </header>
    ${recordCard(d.record, f, epOf(eps, f.key), d.record ? incOf(inc, f.key, d.record.products_fr, d.record.recalls) : null)}
    <div class="split bsplit">
      ${netCard(T('bp.net_title'), T('bp.net_sub'), LEG.plant + LEG.retail + LEG.big + LEG.other)}
      <aside class="card side bside"><div class="h3">${T('bp.plants_h')} <span class="n">${fmt(d.plants_total)}</span></div>
        <p class="bside-s">${T('bp.plants_sub')}</p>
        ${plants.length ? moreList(plants, 12, 'bpls', 'bp.plants_more', bplRow) : `<div class="empty">${T('bp.no_plant')}</div>`}
        ${d.plants_total > plants.length ? `<p class="psc-note">${T('bp.plants_cap', {n: plants.length, total: d.plants_total})}</p>` : ''}
      </aside>
    </div>
    ${partners.length ? `<section class="pv-sec">${pvHead(T('bp.partners_eyebrow'), T('bp.partners_h', {name: f.name}), own.length && role !== 'retail' ? T('bp.partners_sub_own', {name: f.name, own: own.join(', ')}) : T('bp.partners_sub'))}
      ${moreList(partners, 12, 'grid g3 bparts', 'bp.partners_more', partnerCard)}</section>` : ''}
    ${profileCard(d.profile)}
    <div class="shead" style="padding-top:40px"><div><div class="eyebrow"><i data-eb="bp.products_eyebrow"></i>${T('bp.products_eyebrow')}</div><h2>${T('bp.products_h', {products: I.raw(cnt(f.products, 'products'))})}</h2></div></div>
    ${algList(d.products).length ? prodGrid(algList(d.products), '', true, 12) : `<div class="empty">${T('bp.no_product')}</div>`}
    <div class="shead" style="padding-top:40px"><div><div class="eyebrow"><i class="rec"></i>${T('bp.recalls_eyebrow')}</div><h2>${T('bp.recalls_h')}${recs.length ? ` <span class="n">${fmt(d.recalls_total || recs.length)}</span>` : ''}</h2><p>${T('bp.recalls_sub')}</p></div></div>
    ${recs.length ? `<div class="card pv-rlist">${moreList(recs, 10, 'brecs', 'list.all_recalls', bRecallRow)}</div>${d.recalls_total > recs.length ? `<p class="psc-note">${T('bp.recalls_cap', {n: recs.length, total: d.recalls_total})}</p>` : ''}`
      : `<div class="empty">${T('bp.no_recall')}</div>`}
    ${europeSection(d, f)}
    <p class="bfoot"><a class="lnkbtn" href="#/brands">${T('brands.link')} →</a></p>
    ${terminal(j.queries)}`);
  /* the graph: the brand in the middle, its main plants around it, the other brand families made there on the ring */
  const gp = algList(d.graph && d.graph.plants).slice(0, innerWidth < 600 ? 6 : 8), gf = algList(d.graph && d.graph.families).filter(g => g.name && g.name !== f.name);
  const byCode = Object.fromEntries(plants.map(p => [p.code, p]));
  const famCounts = {}, ownerOf = {}, keys = {};
  gf.forEach(g => { famCounts[g.name] = Number(g.products) || 1; ownerOf[g.name] = algList(g.plants).filter(c => gp.includes(c)).map(c => 'p:' + c); keys[g.name] = g.key; });
  const links = []; links.ownerOf = ownerOf;
  const lgSrc = logoSrc(f.name);
  const centers = [{id: 'b:me', label: f.name, kind: 'family', level: 5, cls: 'me', data: Object.assign({ft, size: 62, tagw: Math.min(170, 30 + String(f.name).length * 8.2)}, lgSrc ? {logo: lgSrc} : {})},
    ...gp.map(c => ({id: 'p:' + c, label: plantLabel(c, (byCode[c] || {}).name), kind: 'plant', level: 4}))];
  const extra = gp.map(c => ({id: 'me>' + c, source: 'b:me', target: 'p:' + c, kind: 'bp'}));
  if(gp.length) buildGraph($('#graph'), centers, famCounts, links, extra, {max: innerWidth < 600 ? 14 : 22, keys});
  else { const g = $('#graph'); if(g) g.closest('.net').remove(); }
}

async function viewBrands(qs){
  setTab('brands');
  const q = new URLSearchParams(qs || ''), mins = [50, 100, 250, 500];
  let mn = parseInt(q.get('min') || '100', 10); if(!mins.includes(mn)) mn = 100;
  loading(t('brands.loading'));
  let j = null;
  try{ j = await api('/api/brands/top?min=' + mn + '&limit=20'); }catch(e){ j = null; }
  if(!j || !j.data || !Array.isArray(j.data.most)){ view.innerHTML = wrap(`<div class="empty">${T('brands.off')}</div>`); return; }
  const d = j.data, [eps, inc] = await Promise.all([brandEpisodes(), brandIncidents()]);
  /* incidents next to the notices, when fewer (same plant or same cause within 7 days counts once) */
  const incid = r => { const e = epOf(eps, r.key); return e && Number(e[0]) === Number(r.recalls) ? e : null; };
  const incN = r => { const e = eps && eps[r.key]; return !Number(r.recalls) ? fmt(0) : Array.isArray(e) && Number(e[0]) === Number(r.recalls) ? fmt(e[1]) : ''; };
  /* ranked by incidents per 1,000 when the precomputed file has exactly the families of this ranking, with the same size
     and notices as the live API for every brand it returns; otherwise the notices ranking of the API, as before */
  const pool = Object.entries(inc || {}).filter(([, v]) => Array.isArray(v) && Number(v[1]) >= Number(d.min) && !v[13]);
  const apiRows = [...algList(d.most), ...algList(d.fewest), ...algList(d.biggest)];
  const byInc = pool.length > 0 && pool.length === Number(d.families) && apiRows.every(r => incOf(inc, r.key, r.products_fr, r.recalls));
  const irow = (k, v) => ({key: k, name: v[0], products_fr: v[1], recalls: v[2], incidents: v[3], rate: v[4], grade: v[5], peer_median: v[7]});
  const rows = byInc ? pool.map(([k, v]) => irow(k, v)) : [];
  const most = byInc ? rows.slice().sort((a, b) => b.rate - a.rate || b.products_fr - a.products_fr).slice(0, 20) : algList(d.most);
  const fewest = byInc ? rows.slice().sort((a, b) => a.rate - b.rate || b.products_fr - a.products_fr).slice(0, 20) : algList(d.fewest);
  const big = byInc ? algList(d.biggest).map(r => irow(r.key, inc[r.key])) : algList(d.biggest);
  const medOf = xs => { const a = xs.slice().sort((x, y) => x - y), h = a.length >> 1; return a.length ? (a.length % 2 ? a[h] : (a[h - 1] + a[h]) / 2) : 0; };
  const sub = r => byInc ? `${cnt(r.incidents, 'incidents')}${Number(r.recalls) > Number(r.incidents) ? ` · ${cnt(r.recalls, 'notices')}` : ''} · ${cnt(r.products_fr, 'products')}`
    : `${cnt(r.recalls, 'notices')}${incid(r) ? ` · ${cnt(incid(r)[1], 'incidents')}` : ''} · ${cnt(r.products_fr, 'products')}`;
  const row = (r, i) => `<a class="brow ${famType(r.name)}" href="${brandHref(r.key)}"><span class="br-rank">${i + 1}</span>${flogo(r.name)}
    <span class="br-t"><b>${esc(r.name)}</b><small>${sub(r)}</small></span>
    <span class="br-v"><b>${esc(rate1(r.rate))}</b><small>${T('brands.median', {m: rate1(r.peer_median)})}</small></span></a>`;
  const list = (cls, eyebrowCls, h, sub_, rows_) => `<section class="card blist ${cls}"><div class="bl-h"><div class="eyebrow"><i class="${eyebrowCls}"></i>${T(byInc ? 'brands.inc_per1000' : 'brands.per1000')}</div><h3>${h}</h3><p>${sub_}</p></div>
    <div class="bl-rows">${rows_.map(row).join('')}</div></section>`;
  view.innerHTML = wrap(`<div class="shead"><div><div class="eyebrow"><i class="rec"></i>${T('brands.eyebrow')}</div><h2>${T('brands.title')}</h2>
      <p>${T(byInc ? 'brands.intro_inc' : 'brands.intro')}</p></div>
      <div class="bmin" role="group" aria-label="${T('brands.min_l')}"><span class="vd-lh">${T('brands.min_l')}</span><div class="seg">${mins.map(x => `<a href="#/brands?min=${x}" class="${x === mn ? 'on' : ''}" aria-current="${x === mn}">${T('brands.min_opt', {n: x})}</a>`).join('')}</div></div></div>
    ${caution(T('brands.caution_strong'), T('brands.caution_rest'))}
    <p class="bsum">${byInc ? T('brands.n_families_inc', {n: rows.length, min: d.min, m: rate1(medOf(rows.map(r => r.rate)))}) : T('brands.n_families', {n: d.families, min: d.min, m: rate1(d.median_rate)})}</p>
    <div class="grid g2 blists">
      ${list('most', 'rec', T('brands.most_h'), T('brands.most_sub'), most)}
      ${list('fewest', '', T('brands.fewest_h'), T('brands.fewest_sub'), fewest)}
    </div>
    ${big.length ? `<section class="pv-sec">${pvHead(T('brands.biggest_eyebrow'), T('brands.biggest_h'), T('brands.biggest_sub'))}
      <div class="as-wrap"><table class="as-tab btab"><thead><tr><th>${T('brands.th_brand')}</th><th>${T('brands.th_products')}</th><th>${T('brands.th_notices')}</th><th>${T('brands.th_incidents')}</th><th>${T(byInc ? 'brands.th_inc_rate' : 'brands.th_rate')}</th><th>${T('brands.th_grade')}</th></tr></thead>
      <tbody>${big.map(r => `<tr><td><a class="btab-n ${famType(r.name)}" href="${brandHref(r.key)}">${flogo(r.name)}<span>${esc(r.name)}</span></a></td><td class="num">${fmt(r.products_fr)}</td><td class="num">${fmt(r.recalls)}</td><td class="num">${byInc ? fmt(r.incidents) : incN(r)}</td><td class="num"><b>${esc(rate1(r.rate))}</b> <small>/ ${esc(rate1(r.peer_median))}</small></td><td>${gradePill(r.grade)}</td></tr>`).join('')}</tbody></table></div></section>` : ''}
    <details class="card psc bmethod rec-how"><summary>${T('rec.how')}</summary><p class="rec-cav">${T('rec.caveat')}${d.method && d.method.period ? ' ' + T('rec.period', {from: fdate(d.method.period.from), to: fdate(d.method.period.to)}) : ''}</p>${recMethod(d.method, null, byInc)}</details>
    ${terminal(j.queries)}`);
}

/* ---------- allergens: #/allergens. The backtest, the 14 EU allergens across the graph, every undeclared-allergen notice ---------- */
const ALG_ST = ['listed', 'not_listed', 'no_data', 'no_plant'];
async function viewAllergens(seq){
  setTab('allergens');
  loading(t('algp.loading'));
  let j = null;
  try{ j = await api('/api/allergens/overview'); }catch(e){ j = null; }
  const bj = await backtest();
  if(seq !== routeSeq) return;
  if(!j || !j.data || !Array.isArray(j.data.allergens)){ view.innerHTML = wrap(`<div class="pv"><section class="card pv-off"><h1 class="pv-offh">${T('algp.title')}</h1><p>${T('algp.off')}</p></section>${bj ? btSection(bj, true) : ''}</div>`); return; }
  const d = j.data, info = Math.max(1, Number(d.with_info) || 0);
  const pc = x => I.num(x, {style: 'percent', maximumFractionDigits: x > 0 && x < 0.01 ? 1 : 0});
  const algs = algList(d.allergens).filter(a => a.k).slice().sort((a, b) => (b.contains + b.traces) - (a.contains + a.traces));
  const arow = a => { const c = Number(a.contains) || 0, tr = Number(a.traces) || 0, n = Number(a.notices) || 0;
    return `<div class="arow"><span class="an">${esc(algName(a.k))}</span>
      <span class="ab" role="img" aria-label="${esc(algName(a.k))}: ${esc(pc(c / info))} ${T('alg.contains')}, ${esc(pc(tr / info))} ${T('alg.traces')}"><i class="c" style="width:${Math.min(100, 100 * c / info).toFixed(1)}%"></i><i class="t" style="width:${Math.min(100, 100 * tr / info).toFixed(1)}%"></i></span>
      <span class="av"><b title="${T('alg.contains')}">${esc(pc(c / info))}</b><small title="${T('alg.traces')}">+${esc(pc(tr / info))}</small></span>
      ${n ? `<button type="button" class="anot" data-algf="${esc(a.k)}">${cnt(n, 'notices')}</button>` : `<span class="anot z">${cnt(0, 'notices')}</span>`}</div>`; };
  const notices = algList(d.notices).filter(n => n.id);
  const nrow = n => { const s = ALG_ST.includes(n.status) ? n.status : 'no_data', pl = algList(n.plants);
    return `<a class="list-item anrow" data-algs="${esc(algList(n.allergens).join(' '))}" href="#/recall/${encodeURIComponent(n.id)}">
      <div class="d">${flag(n.country || 'FR')}${fdate(n.date)}</div>
      <div class="t">${ntitle(n, {fallback: t('plant.recall_fallback')})}</div>
      <div class="chips">${algList(n.allergens).map(a => algChip(a, 'u')).join('')}<span class="ast as-${s}">${T('algp.st_' + s)}</span></div>
      ${pl.length ? `<div class="brec-pl">${picon('xs')}<span>${pl.slice(0, 2).map(c => esc(plantShort(c))).join(', ')}</span></div>` : ''}</a>`; };
  const st = d.statuses || {};
  view.innerHTML = wrap(`<div class="pv algp">
    <header class="whead"><div class="eyebrow"><i data-eb="algp.eyebrow"></i>${T('algp.eyebrow')}</div><h1>${T('algp.title')}</h1><p class="lead">${T('algp.lead')}</p></header>
    <section class="card algread"><h3 class="psc-h">${T('algp.read_h')}</h3><ul><li>${T('algp.read1')}</li><li>${T('algp.read2')}</li><li>${T('algp.read3')}</li></ul></section>
    <div id="algbt">${bj ? btSection(bj, true) : ''}</div>
    <div id="cascbt"></div>
    <section class="pv-sec">${pvHead(T('algp.eu14_eyebrow'), T('algp.eu14_h'), T('algp.eu14_sub', {n: I.raw(cnt(d.with_info, 'products')), total: fmt(d.products)}))}
      <div class="card psc aeu">${algs.map(arow).join('')}
        <div class="alg-leg"><span><i class="bc"></i>${T('alg.contains')}</span><span><i class="bt"></i>${T('alg.traces')}</span></div></div></section>
    <section class="pv-sec" id="alglist">${pvHead(T('algp.list_eyebrow'), T('algp.list_h'), T('algp.list_sub', {n: notices.length, listed: st.listed || 0, tested: (st.listed || 0) + (st.not_listed || 0)}), true)}
      <div class="fchips afilt" role="group" aria-label="${T('algp.filter')}"><button type="button" class="fchip on" data-algf="" aria-pressed="true">${T('algp.filter_all')} <b>${fmt(notices.length)}</b></button>${algs.filter(a => a.notices).sort((a, b) => b.notices - a.notices).map(a => `<button type="button" class="fchip" data-algf="${esc(a.k)}" aria-pressed="false">${esc(algName(a.k))} <b>${fmt(a.notices)}</b></button>`).join('')}</div>
      <div class="card pv-rlist">${moreList(notices, 20, 'anlist', 'algp.all_notices', nrow)}</div></section>
    ${terminal(j.queries)}</div>`);
  countIn(view);
  /* filter by allergen: the full list is rendered first, then rows are hidden */
  const box = view.querySelector('#alglist');
  const setF = k => {
    const m = box.querySelector('[data-mlmore]'); if(k && m) m.click();
    box.querySelectorAll('.fchip').forEach(b => { const on = (b.dataset.algf || '') === k; b.classList.toggle('on', on); b.setAttribute('aria-pressed', String(on)); });
    box.querySelectorAll('.anrow').forEach(a => { a.hidden = !!k && !String(a.dataset.algs || '').split(' ').includes(k); });
  };
  cascade().then(cj => { const el = document.getElementById('cascbt'); if(el && cj && seq === routeSeq){ el.innerHTML = cascSection(cj); countIn(el); if(/casc/.test(location.hash)) el.scrollIntoView({block: 'start'}); } });
  view.querySelector('.algp').addEventListener('click', e => { const b = e.target.closest && e.target.closest('[data-algf]'); if(!b) return; e.preventDefault(); setF(b.dataset.algf || ''); if(!box.contains(b)) box.scrollIntoView({behavior: REDUCED ? 'auto' : 'smooth', block: 'start'}); });
}

/* ---------- search ---------- */
async function viewSearch(q){
  setTab('');
  $('#q').value = q;
  loading(t('search.loading'));
  /* all digits (8 to 14): it is a barcode, its product page comes first (and stays there if the search fails) */
  const code = String(q).replace(/[\s.-]/g, ''), isCode = /^\d{8,14}$/.test(code);
  const open = isCode ? `<a class="card srow pv-open" href="#/product/${code}"><div class="thumb">${ICON_SCAN}</div><div><div class="nm">${T('search.open_product', {code})}</div><div class="sub">${T('search.open_product_sub')}</div></div><div class="pv-oa">${ICON_ARROW}</div></a>` : '';
  let j = null;
  try{ j = await api('/api/search?q='+encodeURIComponent(q)); }catch(e){ if(!isCode) throw e; }
  const d = j ? j.data : {plants: [], brands: [], products: []};
  const plants = d.plants.map(p => `<a class="card srow" href="#/plant/${encodeURIComponent(p.plant)}"><div class="ovrow">${picon('sm')}${plantName(p.plant, p.plant_name, p.plant_town)}</div><div><div class="nm">${T(p.kind === 'approved' ? 'search.kind_approved' : p.kind === 'packager' ? 'search.kind_packager' : 'search.kind_other')} · ${flag(p.country)}${esc(country(p.country))}</div><div class="sub">${cnt(p.families,'families')} · ${cnt(p.countries,'countries')} · ${cnt(p.products,'products')}</div></div><div></div></a>`).join('');
  const brands = d.brands.map(b => `<a class="card srow" href="#/plant/${encodeURIComponent(b.plant)}"><div class="ovrow">${picon('sm')}${plantName(b.plant, b.plant_name, b.plant_town)}</div><div><div class="nm">${chip(b.family)} ${T('search.made_here', {n: b.products})}</div><div class="sub">${flag(b.country)}${esc(country(b.country))} · ${T('search.in_plant', {families: I.raw(cnt(b.plant_families,'families'))})}</div></div><div></div></a>`).join('');
  const prods = d.products.map(p => `<a class="card srow" href="#/plant/${encodeURIComponent(p.plant)}"><div class="thumb">${pimg(p.image)}</div><div><div class="nm">${esc(cap(p.name))}</div><div class="sub">${(p.brands||[]).map(esc).join(', ')}</div>${scoreBadges(p)}</div><div class="spl">${esc(plantShort(p.plant, p.plant_name))}</div></a>`).join('');
  const seenF = new Set(), fams = d.brands.filter(b => b.family && !seenF.has(b.key || b.family) && seenF.add(b.key || b.family));
  const none = !plants && !brands && !prods && !isCode;
  view.innerHTML = wrap(`<div class="shead"><div><div class="eyebrow"><i data-eb="search.eyebrow"></i>${T('search.eyebrow')}</div><h2>${T('search.title', {q})}</h2><p>${T('search.intro')}</p></div></div>
    ${open ? `<div class="sgroup">${open}</div>` : ''}
    ${fams.length ? `<div class="sgroup"><div class="h3">${T('search.brand_pages_h')}</div><div class="chips sfams">${fams.map(b => chip(b.family)).join('')}</div></div>` : ''}
    ${plants ? `<div class="sgroup"><div class="h3">${T('search.plants_h')}</div><div class="grid" style="gap:10px">${plants}</div></div>` : ''}
    ${brands ? `<div class="sgroup"><div class="h3">${T('search.brands_h')}</div><div class="grid" style="gap:10px">${brands}</div></div>` : ''}
    ${prods ? `<div class="sgroup"><div class="h3">${T('search.products_h')}</div><div class="grid g2" style="gap:10px">${prods}</div></div>` : ''}
    ${none ? `<div class="empty">${T('search.none')}</div>` : ''}
    ${j ? terminal(j.queries) : ''}`);
}

/* ---------- graph explorer: static/explore.js + explore.css, loaded on first use. #/explore/<plant|brand|product|recall>/<id> ---------- */
let exP = null;
const exLoad = (tag, at) => new Promise((ok, ko) => { const el = Object.assign(document.createElement(tag), at); el.onload = ok; el.onerror = () => ko(new Error(at.src || at.href)); document.head.appendChild(el); });
const exploreLib = () => exP || (exP = Promise.all([exLoad('link', {rel: 'stylesheet', href: '/static/explore.css?v=3'}), exLoad('script', {src: '/static/explore.js?v=3'})]).then(() => window.SPExplore).catch(e => { exP = null; throw e; }));
async function viewExplore(rest, seq){
  setTab('');
  const X = await exploreLib();
  if(seq !== routeSeq) return;
  return X.show(view, rest, {api, recallBase, esc, cap, fmt, flag, country, oval, ntitle, noticeLine, noticeLang, pimg, imgCredit, imgShown, imgNd, logoUrl, logoSrc, famType, brandKey, plantOf, codeTxt, algList, REDUCED, alive: () => seq === routeSeq});
}
/* the way in: "Explore in graph" at the top of the plant, brand, product and recall pages, once the page is drawn */
function exploreBtn(seq){
  const m = /^#\/?(plant|brand|product|recall)\/([^?]+)/.exec(location.hash), w = view.firstElementChild;
  if(seq !== routeSeq || !m || !w || w.querySelector(':scope > .empty, .pv-off, .exrow')) return;
  let k = m[2]; try{ k = encodeURIComponent(decodeURIComponent(k)); }catch(e){ /* keep it as it is */ }
  const back = w.querySelector(':scope > .back'), row = document.createElement('div');
  row.className = 'exrow'; row.style.cssText = 'display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap';
  row.innerHTML = `<a class="btn sm exbtn" href="#/explore/${m[1]}/${k}" style="margin:${back ? '0 0 0 auto' : '24px 0 0 auto'}"><svg class="b1i" aria-hidden="true" style="width:22px;height:22px;margin:-4px 0"><use href="/static/brand/icons.svg?v=1#b1-graphe"/></svg>${T('ex.btn')}</a>`;
  if(back){ back.replaceWith(row); row.prepend(back); } else w.prepend(row);
}

/* ---------- router ---------- */
const HOME_TITLE = document.title;   /* the descriptive <title> of index.html, kept for the home view (SEO) */
async function route(){
  const seq = ++routeSeq;
  document.title = HOME_TITLE;
  /* the recall filters ride after a "?" in the hash (#/recall/17265?asof=2025-01-29&country=Germany): split before decoding */
  const rawH = location.hash.replace(/^#\/?/, ''), qi = rawH.indexOf('?');
  const qs = qi >= 0 ? rawH.slice(qi + 1) : '';
  try{
    const h = decodeURIComponent(qi >= 0 ? rawH.slice(0, qi) : rawH);
    if(!h.startsWith('search/')) $('#q').value = '';
    if(h.startsWith('product/')) return await viewProduct(h.slice(8), seq);
    if(h.startsWith('additive/')) return await viewAdditive(h.slice(9), seq);
    if(h === 'assortment') return await viewAssortment(qs);
    if(h === 'products' && window.SPProducts) return await window.SPProducts.view(view, () => seq === routeSeq);   /* products.js */
    if(h === 'scan'){ await viewRecalls(); if(seq === routeSeq && window.SPScan && !window.SPScan.isOpen()) window.SPScan.open('camera'); return; }
    if(h.startsWith('brand/')) return await viewBrand(h.slice(6), seq);
    if(h === 'brands') return await viewBrands(qs);
    if(h === 'allergens') return await viewAllergens(seq);
    if(h.startsWith('plant/')) return await viewPlant(h.slice(6));
    if(h.startsWith('explore/')) return await viewExplore(h.slice(8), seq);
    if(h.startsWith('recall/')) return await viewRecall(h.slice(7), qs);
    if(h.startsWith('why/')){ const [rid, code] = h.slice(4).split('/'); return await viewWhy(rid, code || ''); }
    if(h.startsWith('search/')) return await viewSearch(h.slice(7));
    if(h === 'inspections') return await viewInspections(seq);
    if(h.startsWith('plants')) return await viewPlants();
    if(h.startsWith('cascades')) return await viewCascades();
    if(h.startsWith('cascade/')){ const [c, st] = h.slice(8).split('/'); return await viewCascade(c, st || ''); }
    return await viewRecalls(h === 'recalls' ? qs : '');
  }catch(e){
    console.error(e);
    view.innerHTML = wrap(`<div class="empty">${T('app.error', {msg: e.message})}</div>`);
  }finally{ exploreBtn(seq); if(seq === routeSeq) inspFill(); }
}
$('#searchform').addEventListener('submit', e => { e.preventDefault(); const q = $('#q').value.trim(); if(q.length > 1) location.hash = '#/search/'+encodeURIComponent(q); });
window.addEventListener('hashchange', () => { stopPlay(); window.scrollTo(0,0); route(); });
/* the logo credit comes from logos.js in English: known wordings are shown in the active language */
const CREDIT_KEYS = {'Logos: Wikimedia Commons via Wikidata. Trademarks belong to their owners.': 'footer.logos_credit',
  'Logos: Wikimedia Commons via Wikidata, and brand websites. Trademarks belong to their owners.': 'footer.logos_credit_sites'};
/* "Official recalls from N European countries": N comes from the graph (/api/stats), never written by hand */
let statsAllP = null;
const statsAll = () => statsAllP || (statsAllP = api('/api/stats').then(j => j.data).catch(e => { statsAllP = null; throw e; }));
function showEuSources(){
  statsAll().then(d => { const n = Number(d && d.recall_countries_n) || 0, el = document.getElementById('eu-sources');
    if(el && n > 1){ el.innerHTML = T('footer.eu_html', {n}); el.hidden = false; } }).catch(() => {});
}
/* a translated notice title: tap its language badge to read the original, tap again for the English text */
document.addEventListener('click', e => {
  const b = e.target.closest && e.target.closest('button.sp-src.tr[data-orig]');
  if(!b) return;
  e.preventDefault(); e.stopPropagation();
  const el = b.previousElementSibling;
  if(!el || !el.classList.contains('ntitle')) return;
  const on = b.getAttribute('aria-pressed') !== 'true';
  el.textContent = on ? b.dataset.orig : b.dataset.en;
  el.setAttribute('lang', on ? b.dataset.l : 'en');
  b.setAttribute('aria-pressed', String(on));
  b.classList.toggle('on', on);
}, true);
function showCredit(){ try{ const c = HAS_LOGOS() && window.SPLogos.credit; const el = document.getElementById('logo-credit'); if(c && el){ el.textContent = CREDIT_KEYS[c] ? t(CREDIT_KEYS[c]) : c; el.hidden = false; } }catch(e){} }
/* brand logos load their JSON asynchronously: wait a moment before the first render, re-render if they arrive later */
/* the dictionaries (static/i18n) are needed before the first render too */
let firstDone = false;
const ready = (window.SPLogos && window.SPLogos.ready) ? window.SPLogos.ready : null;
const langReady = I.ready.catch(e => console.warn(e));
if(ready){
  Promise.all([langReady, Promise.race([ready, new Promise(r => setTimeout(r, 1200))])]).then(() => { firstDone = true; showCredit(); showEuSources(); route(); });
  ready.then(() => langReady).then(() => { if(!firstDone || !HAS_LOGOS()) return; showCredit(); if(!playTimer) route(); });
}else{ langReady.then(() => { firstDone = true; showEuSources(); route(); }); }
/* language switch: re-render the current view where it was */
I.on(() => { if(!firstDone) return; stopPlay(); showCredit(); showEuSources(); const y = window.scrollY; route().then(() => { if(y) window.scrollTo(0, y); }); });
})();
