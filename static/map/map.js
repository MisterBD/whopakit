(function () {
  'use strict';

  /* Whopakit map of Europe. Data: map.json (plants, countries, French départements), europe.geojson (countries, Natural
     Earth), departements.geojson (France). Built by build_map.py from the graph, the official lists of approved plants
     and GeoNames. Plant keys: c code, k a(pproved)/p(ackager), la/lo position, q how it is placed (s registered site,
     c town, z postcode, r region, n country centre), co country (absent for France), d French département, cm town,
     n name, p products, f brand families, b brands, r recalls, fam main brand families. */
  var C = {
    sage: '#8FB08F', terra: '#C9654C', terraD: '#8E3B28', ink: '#2F3A2F', ochre: '#E3AE62', land: '#FFFFFF',
    border: '#C5D0BE', rampLo: [0xF3, 0xD9, 0xD1], rampHi: [0x8E, 0x3B, 0x28]
  };
  var I = window.SPI18n;
  var EN = {
    'map.products': ['product', 'products'], 'map.families': ['brand family', 'brand families'],
    'map.recalls': ['recall', 'recalls'], 'map.plants': ['plant', 'plants']
  };
  function t(k, v) { return I ? I.t(k, v) : k; }
  function cntWord(key, n) { // existing plural labels of the site (lbl.*), English if the dictionary is not there
    if (I && I.has('lbl.' + key + '.other')) return I.t('lbl.' + key, { n: n });
    var e = EN['map.' + key]; return e ? e[n === 1 ? 0 : 1] : key;
  }
  function fmt(n) { return I ? I.num(n) : new Intl.NumberFormat('en-GB').format(n); }
  function cnt(n, key) { return fmt(n) + ' ' + cntWord(key, n); }
  function round(n) { // round figures for the headline tiles, exact ones in the detail
    if (n < 1000) return fmt(n);
    var step = n < 10000 ? 100 : 1000;
    return fmt(Math.round(n / step) * step);
  }
  var esc = function (s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  };
  var $ = function (id) { return document.getElementById(id); };
  function countryName(cc) { try { return (I && I.country(cc)) || cc; } catch (e) { return cc; } }
  /* local SVG flags (static/brand/flags, flag-icons, MIT), never emoji: Windows shows emoji flags as two letters */
  var FLAGS = ['ad','ae','al','am','ar','at','au','az','ba','be','bg','bl','br','by','ca','ch','ci','cl','cn','co','cy','cz','de','dk','dz','ec','ee','eg','es','eu','fi','fo','fr','gb','ge','gf','gg','gi','gl','gp','gr','hk','hr','hu','id','ie','il','im','in','is','it','je','jo','jp','kr','kw','lb','li','lt','lu','lv','ma','mc','md','me','mf','mk','mq','mt','mx','my','nc','nl','no','nz','pe','pf','ph','pl','pm','pt','qa','re','ro','rs','ru','sa','se','sg','si','sk','sm','sn','th','tn','tr','tw','ua','us','uy','va','vn','wf','xk','yt','za'];
  function flag(cc) {
    cc = String(cc || '').toLowerCase();
    if (cc === 'uk') cc = 'gb';
    if (cc === 'el') cc = 'gr';
    if (FLAGS.indexOf(cc) < 0) return '';
    return '<img class="flag" src="/static/brand/flags/' + cc + '.svg" alt="" aria-hidden="true" width="18" height="13">';
  }
  function lerpColor(x) {
    x = Math.max(0, Math.min(1, x));
    var a = C.rampLo, b = C.rampHi;
    return 'rgb(' + [0, 1, 2].map(function (i) { return Math.round(a[i] + (b[i] - a[i]) * x); }).join(',') + ')';
  }

  var isTouch = (window.matchMedia && matchMedia('(pointer: coarse)').matches);
  var isSheet = function () { return window.matchMedia && matchMedia('(max-width: 960px)').matches; };

  var map = L.map('map', {
    preferCanvas: true, zoomSnap: 0.25, zoomControl: true, minZoom: 3, maxZoom: 15, worldCopyJump: false,
    renderer: L.canvas({ padding: 0.5, tolerance: isTouch ? 9 : 3 })
  });
  var EUROPE = [[36.0, -10.5], [60.5, 28.5]];
  map.fitBounds(EUROPE);
  map.setMaxBounds([[20, -45], [78, 65]]);

  // close-up detail only: OpenStreetMap tiles from zoom 8, under the local layers
  var attr = '&copy; <a href="https://www.openstreetmap.org/copyright" rel="noopener">OpenStreetMap</a> contributors';
  var tiles = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { attribution: attr, maxZoom: 19, minZoom: 8, className: 'sober-tiles' });
  map.attributionControl.addAttribution('<a href="https://www.naturalearthdata.com" rel="noopener">Natural Earth</a>, <a href="https://www.geonames.org" rel="noopener">GeoNames</a>');

  var state = { data: null, byCode: {}, deptLayers: {}, countryLayers: {}, deptName: {}, bubbles: [], group: L.layerGroup(), sel: null, selRing: null };
  var tip = L.tooltip({ className: 'sp-tip', direction: 'top', offset: [0, -4], permanent: false });

  function radiusFor(p) { return Math.max(2.2, Math.min(20, 1.6 + 0.62 * Math.sqrt(p.p))); }
  function colorFor(r) { return r === 0 ? C.sage : (r < 10 ? C.terra : C.terraD); }
  function approx(p) { return p.q === 'r' || p.q === 'n'; }

  // ---------- plant panel ----------
  function ovalHtml(p) {
    var code = p.c;
    if (/^EMB-/.test(code)) return '<div class="oval emb" aria-label="' + esc(t('map.oval_emb')) + '"><span class="o-mid">EMB ' + esc(code.slice(4)) + '</span></div>';
    var parts = code.split('-'), cc = parts.shift();
    var mid = cc === 'FR' && /^(\d{2,3}|2[AB])$/.test(parts[0]) && parts.length >= 2 ? parts.slice(0, 3).join('.') : parts.join(' ').slice(0, 24);
    var bot = { FR: 'CE', DE: 'EG', IT: 'CE', ES: 'CE', AT: 'EG', PL: 'WE', PT: 'CE', BE: 'EG', NL: 'EG', UK: 'EC' }[cc] || 'EC';
    return '<div class="oval" aria-label="' + esc(t('map.oval')) + '"><span class="o-top">' + esc(cc) + '</span><span class="o-mid">' + esc(mid) + '</span><span class="o-bot">' + bot + '</span></div>';
  }

  function panelHtml(p) {
    var cc = p.co || 'FR';
    var region = cc === 'FR' && p.d ? state.deptName[p.d] : '';
    var place = [p.cm, region, flag(cc) + esc(countryName(cc))].filter(Boolean);
    var title = p.n || p.cm || p.c;
    var where = (p.n ? place : place.slice(1)).map(function (x, i) { return x.indexOf('<span') === 0 ? x : esc(x); }).join(', ');
    var note = { s: 'map.pos_s', c: 'map.pos_c', z: 'map.pos_z', r: 'map.pos_r', n: 'map.pos_n' }[p.q] || 'map.pos_c';
    var fams = (p.fam || []).length ? '<p class="fam"><b>' + esc(t('map.top_fams')) + '</b>' + p.fam.map(esc).join(', ') + '</p>' : '';
    return '<button class="close" type="button" aria-label="' + esc(t('map.close')) + '">&times;</button>' +
      ovalHtml(p) +
      '<h3>' + esc(title) + '</h3>' +
      (where ? '<div class="where">' + where + '</div>' : '') +
      '<div class="kpis">' +
      '<div class="kpi"><b>' + fmt(p.p) + '</b><span>' + esc(cntWord('products', p.p)) + '</span></div>' +
      '<div class="kpi"><b>' + fmt(p.f) + '</b><span>' + esc(cntWord('families', p.f)) + '</span></div>' +
      '<div class="kpi rec' + (p.r === 0 ? ' zero' : '') + '"><b>' + fmt(p.r) + '</b><span>' + esc(cntWord('recalls', p.r)) + '</span></div>' +
      '</div>' + fams +
      '<p class="note' + (approx(p) ? ' ap' : '') + '">' + esc(t(note)) + '</p>' +
      '<a class="cta" href="/#/plant/' + encodeURIComponent(p.c) + '">' + esc(t('map.open')) + ' &rarr;</a>';
  }

  function select(p, opts) {
    opts = opts || {};
    state.sel = p;
    var panel = $('panel');
    panel.innerHTML = panelHtml(p);
    panel.hidden = false;
    panel.querySelector('.close').addEventListener('click', clearSel);
    if (state.selRing) map.removeLayer(state.selRing);
    state.selRing = L.circleMarker([p.la, p.lo], { radius: radiusFor(p) + 5, color: C.ochre, weight: 3, fill: false, interactive: false }).addTo(map);
    var ll = L.latLng(p.la, p.lo);
    if (opts.zoom) {
      var zz = Math.max(map.getZoom(), approx(p) ? 7 : 11), tp = map.project(ll, zz);
      if (isSheet()) tp.y += map.getSize().y * 0.30;
      map.setView(map.unproject(tp, zz), zz, { animate: true });
    } else if (isSheet()) {
      var z = map.getZoom(), pt = map.project(ll, z);
      pt.y += map.getSize().y * 0.30;
      map.setView(map.unproject(pt, z), z, { animate: true });
    } else if (!map.getBounds().pad(-0.12).contains(ll)) {
      map.panTo(ll, { animate: false });
    }
  }
  function placePanel() {
    var panel = $('panel');
    var target = isSheet() ? document.querySelector('.mapwrap') : $('side');
    if (panel.parentNode !== target) {
      if (isSheet()) target.appendChild(panel); else target.insertBefore(panel, target.firstChild);
    }
  }
  placePanel();
  if (window.matchMedia) {
    var mq = matchMedia('(max-width: 960px)');
    (mq.addEventListener ? mq.addEventListener.bind(mq, 'change') : mq.addListener.bind(mq))(placePanel);
  }
  function clearSel() {
    state.sel = null;
    $('panel').hidden = true;
    if (state.selRing) { map.removeLayer(state.selRing); state.selRing = null; }
  }

  // ---------- dots ----------
  function buildBubbles(plants) {
    plants.forEach(function (p) {
      var ap = approx(p);
      var m = L.circleMarker([p.la, p.lo], {
        radius: radiusFor(p), stroke: true, color: '#FFFFFF', weight: 0.8, opacity: ap ? 0.5 : 0.95,
        fillColor: colorFor(p.r), fillOpacity: ap ? 0.32 : (p.k === 'p' ? 0.7 : 0.88), bubblingMouseEvents: false
      });
      m.on('click', function () { select(p); });
      m.on('mouseover', function (e) {
        if (isTouch) return;
        tip.setContent(esc(p.n || p.cm || p.c) + ': ' + esc(cnt(p.r, 'recalls')));
        tip.setLatLng(e.latlng);
        map.openTooltip(tip);
        map.getContainer().style.cursor = 'pointer';
      });
      m.on('mouseout', function () { map.closeTooltip(tip); map.getContainer().style.cursor = ''; });
      p._m = m;
      state.byCode[p.c] = p;
    });
    // drawing order: approximate first, then sage, terracotta, dark; big under small within a class
    state.bubbles = plants.slice().sort(function (a, b) {
      var ka = (approx(a) ? 0 : 3) + (a.r === 0 ? 0 : (a.r < 10 ? 1 : 2)), kb = (approx(b) ? 0 : 3) + (b.r === 0 ? 0 : (b.r < 10 ? 1 : 2));
      return ka - kb || b.p - a.p;
    });
  }

  function renderBubbles() {
    var withPack = $('t-pack').checked, withApprox = $('t-approx').checked;
    state.group.clearLayers();
    state.bubbles.forEach(function (p) {
      if ((withPack || p.k === 'a') && (withApprox || !approx(p))) state.group.addLayer(p._m);
    });
    if (state.selRing) state.selRing.bringToFront();
    if (state.sel && ((!withPack && state.sel.k === 'p') || (!withApprox && approx(state.sel)))) clearSel();
  }

  // ---------- countries (base map) and French départements ----------
  function buildCountries(geo, countries) {
    var byCode = {};
    countries.forEach(function (c) { byCode[c.code] = c; });
    var landOp = 1;
    function styleFor(f) {
      var has = !!byCode[f.properties.iso];
      return { fillColor: has ? C.land : '#F4F6F3', fillOpacity: landOp, color: C.border, weight: 0.8, opacity: 1 };
    }
    var layer = L.geoJSON(geo, {
      style: styleFor,
      onEachFeature: function (f, l) {
        var iso = f.properties.iso, c = byCode[iso];
        if (c) state.countryLayers[iso] = l;
        l.on('mouseover', function (e) {
          if (!c || iso === 'FR') return;
          l.setStyle({ weight: 2, color: C.ink });
          tip.setContent(esc(countryName(iso)) + ': ' + esc(cnt(c.plants, 'plants')) + ', ' + esc(cnt(c.recalls, 'recalls')));
          tip.setLatLng(e.latlng);
          if (!isTouch) map.openTooltip(tip);
        });
        l.on('mousemove', function (e) { if (!isTouch && c && iso !== 'FR') tip.setLatLng(e.latlng); });
        l.on('mouseout', function () { l.setStyle(styleFor(f)); map.closeTooltip(tip); });
        l.on('click', function () { if (c) zoomCountry(iso); });
      }
    }).addTo(map);
    function fade() {
      var z = map.getZoom();
      landOp = z < 8 ? 1 : 0.15;
      layer.eachLayer(function (l) { l.setStyle({ fillOpacity: landOp }); });
      if (z >= 8 && !map.hasLayer(tiles)) tiles.addTo(map); else if (z < 8 && map.hasLayer(tiles)) map.removeLayer(tiles);
    }
    map.on('zoomend', fade);
    return layer;
  }
  var COUNTRY_VIEW = { FR: [[41.2, -5.6], [51.3, 9.9]], ES: [[35.9, -9.5], [43.9, 3.4]], PT: [[36.9, -9.6], [42.2, -6.1]],
    NO: [[57.8, 4.5], [65, 31]], IT: [[36.6, 6.6], [47.1, 18.6]], GB: [[49.9, -8.2], [58.7, 1.8]], GR: [[34.8, 19.3], [41.8, 28.3]] };
  function zoomCountry(iso) {
    var v = COUNTRY_VIEW[iso];
    if (v) map.fitBounds(v, { padding: [16, 16] });
    else if (state.countryLayers[iso]) map.fitBounds(state.countryLayers[iso].getBounds(), { padding: [16, 16] });
  }

  function buildDepts(geo, depts) {
    var byCode = {}, max = 0;
    depts.forEach(function (d) { byCode[d.code] = d; state.deptName[d.code] = d.name; if (d.recalls > max) max = d.recalls; });
    var fillOp = 0.8;
    function styleFor(f) {
      var d = byCode[f.properties.code];
      return { fillColor: lerpColor(d ? Math.sqrt(d.recalls / max) : 0), fillOpacity: fillOp, color: '#FFFFFF', weight: 0.8, opacity: 1 };
    }
    var layer = L.geoJSON(geo, {
      style: styleFor,
      onEachFeature: function (f, l) {
        var code = f.properties.code, d = byCode[code];
        state.deptLayers[code] = l;
        l.on('mouseover', function (e) {
          l.setStyle({ weight: 2, color: C.ink });
          tip.setContent(esc(f.properties.nom) + ': ' + esc(cnt(d ? d.recalls : 0, 'recalls')) + ', ' + esc(cnt(d ? d.plants : 0, 'plants')));
          tip.setLatLng(e.latlng);
          if (!isTouch) map.openTooltip(tip);
        });
        l.on('mousemove', function (e) { if (!isTouch) tip.setLatLng(e.latlng); });
        l.on('mouseout', function () { l.setStyle(styleFor(f)); map.closeTooltip(tip); });
        l.on('click', function () { map.fitBounds(l.getBounds(), { padding: [24, 24] }); });
      }
    }).addTo(map);
    function fadeFill() {
      var z = map.getZoom();
      fillOp = z <= 7 ? 0.8 : Math.max(0.16, 0.8 - (z - 7) * 0.16);
      layer.eachLayer(function (l) { l.setStyle({ fillOpacity: fillOp }); });
    }
    map.on('zoomend', fadeFill);
    return { max: max, layer: layer };
  }

  // ---------- side: countries, départements, precision table ----------
  function buildCountryRank(countries) {
    var max = countries.reduce(function (m, c) { return Math.max(m, c.plants); }, 1);
    var FIRST = 6;
    $('crank').innerHTML = countries.map(function (c, i) {
      return '<li' + (i >= FIRST ? ' class="more"' : '') + '><button type="button" data-cc="' + esc(c.code) + '" aria-label="' + esc(countryName(c.code) + ': ' + cnt(c.plants, 'plants') + ', ' + cnt(c.recalls, 'recalls')) + '">' +
        '<span class="n">' + flag(c.code) + '</span><span class="dn">' + esc(countryName(c.code)) + '</span><span class="c">' + fmt(c.plants) +
        (c.recalls ? '<small>' + fmt(c.recalls) + '</small>' : '') + '</span>' +
        '<span class="bar"><i style="width:' + Math.max(2, Math.round(100 * Math.sqrt(c.plants / max))) + '%"></i></span></button></li>';
    }).join('');
    moreButton('crank', 'cmore', t('map.all_countries', { n: countries.length }));
  }
  function buildRanking(depts) {
    var top = depts.slice().sort(function (a, b) { return b.recalls - a.recalls || a.name.localeCompare(b.name); }).slice(0, 10);
    var max = top[0].recalls || 1, FIRST = 5;
    $('rank').innerHTML = top.map(function (d, i) {
      return '<li' + (i >= FIRST ? ' class="more"' : '') + '><button type="button" data-code="' + esc(d.code) + '" aria-label="' + esc(d.name + ': ' + cnt(d.recalls, 'recalls')) + '">' +
        '<span class="n">' + (i + 1) + '</span><span class="dn">' + esc(d.name) + '</span><span class="c">' + fmt(d.recalls) + '</span>' +
        '<span class="bar"><i style="width:' + Math.max(3, Math.round(100 * d.recalls / max)) + '%"></i></span></button></li>';
    }).join('');
    moreButton('rank', 'dmore', t('map.top10'));
  }
  function moreButton(listId, cls, label) {
    var list = $(listId), old = list.parentNode.querySelector('.' + cls);
    if (old) old.remove();
    if (!list.querySelector('li.more') || list.classList.contains('open')) return;
    var b = document.createElement('button');
    b.type = 'button'; b.className = 'rmore ' + cls; b.textContent = label;
    b.addEventListener('click', function () { list.classList.add('open'); b.remove(); });
    list.parentNode.appendChild(b);
  }
  function buildPrecision(countries) {
    var pct = function (x) { return '<b>' + fmt(Math.round(x)) + '%</b><span class="pb"><i style="width:' + Math.round(x) + '%"></i></span>'; };
    $('prec').innerHTML = '<thead><tr><th>' + esc(t('map.th_country')) + '</th><th>' + esc(t('map.th_plants')) + '</th><th>' + esc(t('map.th_town_pct')) + '</th><th>' +
      esc(t('map.th_town')) + '</th><th>' + esc(t('map.th_postcode')) + '</th><th>' + esc(t('map.th_region')) + '</th><th>' + esc(t('map.th_centre')) + '</th></tr></thead><tbody>' +
      countries.map(function (c) {
        return '<tr><td>' + flag(c.code) + esc(countryName(c.code)) + '</td><td>' + fmt(c.plants) + '</td><td class="pc">' + pct(c.by_town_pct) + '</td><td>' + fmt(c.site + c.town) +
          '</td><td>' + fmt(c.postcode) + '</td><td>' + fmt(c.region) + '</td><td>' + fmt(c.centre) + '</td></tr>';
      }).join('') + '</tbody>';
  }
  function fillTexts() {
    var d = state.data, s = d.stats;
    $('s-plants').textContent = round(s.plants);
    $('s-plants-lab').textContent = t('map.s_plants_n', { n: s.countries });
    $('s-plants-sub').textContent = t('map.s_plants_sub', { n: fmt(s.plants), a: fmt(s.approved), p: fmt(s.packagers) });
    $('s-recalls').textContent = round(s.recalls_linked);
    $('s-recalls-sub').textContent = t('map.s_recalls_sub', { n: fmt(s.recalls_linked), fr: fmt(s.recalls_linked_fr), eu: fmt(s.recalls_linked - s.recalls_linked_fr) });
    $('s-town').textContent = fmt(Math.round(s.by_town_pct)) + '%';
    buildCountryRank(d.countries);
    buildRanking(d.departments);
    buildPrecision(d.countries);
    if (state.sel) select(state.sel);
  }

  // ---------- boot ----------
  function load(url) { return fetch(url).then(function (r) { if (!r.ok) throw new Error(url + ' ' + r.status); return r.json(); }); }

  Promise.all([load('map.json?v=3'), load('europe.geojson?v=1'), load('departements.geojson'), I ? I.ready.catch(function () {}) : null]).then(function (res) {
    var data = res[0];
    state.data = data;
    buildCountries(res[1], data.countries);
    var dep = buildDepts(res[2], data.departments);
    $('ramp-max').textContent = fmt(dep.max);
    buildBubbles(data.plants);
    state.group.addTo(map);
    renderBubbles();
    fillTexts();
    $('t-pack').addEventListener('change', renderBubbles);
    $('t-approx').addEventListener('change', renderBubbles);
    $('crank').addEventListener('click', function (e) {
      var b = e.target.closest('button[data-cc]');
      if (!b) return;
      zoomCountry(b.getAttribute('data-cc'));
      if (isSheet()) $('map').scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
    $('rank').addEventListener('click', function (e) {
      var b = e.target.closest('button[data-code]');
      if (!b) return;
      var l = state.deptLayers[b.getAttribute('data-code')];
      if (l) {
        map.fitBounds(l.getBounds(), { padding: [24, 24] });
        if (isSheet()) $('map').scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    });
    if (I && I.on) I.on(fillTexts);
    $('loading').classList.add('gone');
    document.body.setAttribute('data-ready', '1');
    // deep link: ?plant=CODE (first map) or #CODE (link of the plant page)
    var q = new URLSearchParams(location.search).get('plant') || decodeURIComponent((location.hash || '').slice(1));
    if (q && state.byCode[q]) select(state.byCode[q], { zoom: true });
  }).catch(function (err) {
    console.error(err);
    $('loading').textContent = t('map.error');
  });

  window.__whopakitMap = { map: map, state: state, select: select };
})();
