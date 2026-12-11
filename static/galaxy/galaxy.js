/* Whopakit galaxy: sigma.js v3 + graphology, data from galaxy.json (scripts/galaxy/export_galaxy.py). */
(function () {
  "use strict";
  // palette v4 "terroir" (PALETTE-V4.md): sage plants, apricot own labels, linen blue big brands, stone countries
  const COL = { plant: "#8FB08F", plantInk: "#3F5E45", retail: "#E3AE62", group: "#8FAAC8", brand: "#C3D3E4", country: "#B3AEA4", dim: "#E3E8DF" };
  // sigma blends WebGL colors as premultiplied alpha: on a light background a plain rgba() edge adds light (white haze),
  // so edge colors are premultiplied here to read as thin, semi-transparent tinted lines
  const EDGE_RGB = { retail: [196, 134, 52], group: [84, 120, 168], brand: [112, 142, 182], country: [138, 132, 122] };
  const LOGO_KEY = "sp.galaxy.logos";
  const readPref = () => { try { return localStorage.getItem(LOGO_KEY) !== "off"; } catch (e) { return true; } };
  const savePref = (on) => { try { localStorage.setItem(LOGO_KEY, on ? "on" : "off"); } catch (e) { /* private mode: not remembered */ } };
  const pm = (rgb, a) => `rgba(${Math.round(rgb[0] * a)},${Math.round(rgb[1] * a)},${Math.round(rgb[2] * a)},${a})`;
  // interface texts: static/i18n (SPI18n); country names come from Intl in the active language
  const I = window.SPI18n;
  const t = (k, v) => I.t(k, v);
  const T = (k, v) => I.h(k, v);
  const fmt = (n) => I.num(n);
  const cname = (cc) => I.country(cc) || cc;
  const lbl = (n, k) => esc(t("lbl." + k, { n: Number(n) || 0 }));
  const cnt = (n, k) => esc(fmt(n) + " " + t("lbl." + k, { n: Number(n) || 0 }));
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const prettyCode = (c) => { const p = c.split("-"); return p.length > 1 ? p[0] + " " + p.slice(1).join(".") : c; };
  // country flags (nav lot, 11/12): local SVG files (flag-icons, MIT) in /static/brand/flags, the same set as the app
  const FLAGS = new Set("ad ae al am ar at au az ba be bg bl br by ca ch ci cl cn co cy cz de dk dz ec ee eg es eu fi fo fr gb ge gf gg gi gl gp gr hk hr hu id ie il im in is it je jo jp kr kw lb li lt lu lv ma mc md me mf mk mq mt mx my nc nl no nz pe pf ph pl pm pt qa re ro rs ru sa se sg si sk sm sn th tn tr tw ua us uy va vn wf xk yt za".split(" "));
  const flagUrl = (cc) => { let c = String(cc || "").toLowerCase(); if (c === "uk") c = "gb"; if (c === "el") c = "gr"; return FLAGS.has(c) ? "/static/brand/flags/" + c + ".svg" : null; };
  const flagImg = (cc) => { const u = flagUrl(cc); return u ? `<img class="cfl" src="${u}" alt="" width="18" height="14" decoding="async">` : ""; };
  // the WebGL node: the flag as a small rounded rectangle inside the node circle (transparent around it), never a disc
  function composeFlag(src) {
    return new Promise((resolve) => {
      const im = new Image();
      im.decoding = "async";
      im.onload = () => {
        try {
          const S = 256, c = document.createElement("canvas");
          c.width = c.height = S;
          const g = c.getContext("2d"), w = S * 0.8, h = S * 0.6, x = (S - w) / 2, y = (S - h) / 2;
          g.save(); g.beginPath(); g.roundRect(x, y, w, h, 16); g.clip(); g.drawImage(im, x, y, w, h); g.restore();
          g.lineWidth = 8; g.strokeStyle = "rgba(47,58,47,0.28)"; g.beginPath(); g.roundRect(x + 4, y + 4, w - 8, h - 8, 13); g.stroke();
          resolve(c.toDataURL("image/png"));
        } catch (e) { resolve(null); }
      };
      im.onerror = () => resolve(null);
      im.src = src;
    });
  }
  function loadFlags() {
    graph.forEachNode((id, a) => {
      if (a.kind !== "country") return;
      const u = flagUrl(a.raw.cc);
      if (u) composeFlag(u).then((img) => { if (img) { graph.setNodeAttribute(id, "flagImg", img); } });
    });
  }

  // Factory pictogram (home-made, Tabler-like): sawtooth roof, chimney, three windows cut out (evenodd).
  const FACTORY_D = "M2 21.5V10.2l5.2 3.4v-3.4l5.2 3.4v-3.4l4.1 2.7V3.3c0-.5.4-.8.8-.8h2.9c.5 0 .8.4.8.8v18.2z"
    + "M4.6 15.9h2.3v2.6H4.6zM9.8 15.9h2.3v2.6H9.8zM15 15.9h2.3v2.6H15z";
  const factorySvg = (fill, px) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"${px ? ` width="${px}" height="${px}"` : ""} aria-hidden="true"><path fill="${fill}" fill-rule="evenodd" d="${FACTORY_D}"/></svg>`;
  // plant node = one pre-drawn image: sage disc, dark sage contour, white factory (dimmed variant when out of focus)
  const plantSvg = (fill, ring, picto) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256">`
    + `<circle cx="128" cy="128" r="117" fill="${fill}" stroke="${ring}" stroke-width="20"/>`
    + `<g transform="translate(128 130) scale(6.3) translate(-11.25 -12)"><path fill="${picto}" fill-rule="evenodd" d="${FACTORY_D}"/></g></svg>`;
  const svgUrl = (s) => "data:image/svg+xml;charset=utf-8," + encodeURIComponent(s);
  const PLANT_IMG = svgUrl(plantSvg(COL.plant, COL.plantInk, "#FFFFFF"));
  const PLANT_IMG_DIM = svgUrl(plantSvg(COL.dim, "#D3DACE", "#F1F4EE"));
  const factoryBadge = (color, cls) => `<i class="fac ${cls || ""}" style="background:${color}">${factorySvg("currentColor")}</i>`;
  // product photos (Open Food Facts, plant panel): /static/brand/offimg.js, loaded after this file like on the other pages,
  // sends them to the Open Food Facts mirror on AWS and calls window.spFail once every source has failed. This page has no
  // sp.js placeholder, so that last step is defined here: a plain picture icon in place of a broken image.
  const NOPHOTO = `<span class="nophoto" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4.5" width="18" height="15" rx="2.5"/><circle cx="9" cy="10" r="1.7"/><path d="m20.5 16-4.8-4.8L7 19.5"/></svg></span>`;
  if (typeof window.spFail !== "function") window.spFail = (el) => { if (el && el.parentNode) el.outerHTML = NOPHOTO; };

  let graph, renderer, data;
  const state = { hovered: null, selected: null, mode: "all", focus: null, focusSet: null, countries: true, logos: readPref() };
  const drag = { node: null, moved: false, any: false };  // node dragging with a mouse (wireDrag)

  // ---------------------------------------------------------------- phones (mobile lot, 11/12)
  // Same graph, framed for a narrow portrait screen: the sigma stage fills the screen, the header and the bottom dock
  // float over it, and the camera frames the graph in the free band between them (or between the menu row and the
  // bottom sheet when a panel is open). The layout is turned a quarter turn when that band is taller than wide, labels
  // are larger, haloed and placed without overlap. Nothing here runs on screens wider than 760 px.
  const PHONE_MQ = window.matchMedia("(max-width: 760px)");
  const isPhone = () => PHONE_MQ.matches;
  const PHONE_LABEL = 14;
  const phone = { rotated: false, atHome: false, touch: false, band: null, labels: [], ctx: null, defaultLabel: null };
  // "Legend" is not in the shared dictionaries yet: a galaxy.legend key there wins over this local fallback
  const LEGEND_WORD = { en: "Legend", fr: "Légende", de: "Legende", es: "Leyenda", it: "Legenda", nl: "Legenda", pl: "Legenda", pt: "Legenda" };
  const legendWord = () => (I.has && I.has("galaxy.legend") ? t("galaxy.legend") : LEGEND_WORD[I.lang && I.lang()] || LEGEND_WORD.en);
  // same for the Reset button (galaxy.reset, galaxy.reset_title): a dictionary cached before the keys existed still gets a label
  const RESET_WORD = { en: "Reset", fr: "Réinitialiser", de: "Zurücksetzen", es: "Restablecer", it: "Reimposta", nl: "Resetten", pl: "Resetuj", pt: "Repor" };
  const resetWord = () => (I.has && I.has("galaxy.reset") ? t("galaxy.reset") : RESET_WORD[I.lang && I.lang()] || RESET_WORD.en);

  // ---------------------------------------------------------------- logos (Wikidata P154, shown live from Wikimedia Commons)
  const LOGO = () => (window.SPLogos && window.SPLogos.loaded ? window.SPLogos : null);
  const logoUrl = (key, name) => { const L = LOGO(); return L && state.logos ? (L.get(key) || (name ? L.get(name) : null)) : null; };
  // own labels, big groups and known brands always get a picture: their logo, or a badge with their name (short names) or
  // initial(s) when they have none (Netto and Coop, on purpose: each name covers several national chains) or when the
  // logo fails to load (Wikimedia Commons down or rate limited); other brands keep the plain disc of the legend
  const wantsBadge = (r) => !!r && (r.ft === "retailer" || !!r.big || !!r.known);
  const initials = (name, max) => {
    const s = String(name || "").trim();
    if (s.length <= max) return s;
    const w = s.split(/[\s\-.'’&/]+/).filter(Boolean);
    return (w.length > 1 ? w[0][0] + w[1][0] : w.length ? w[0][0] : "").toUpperCase();
  };
  // a family's picture in the panel (head: the bubble next to the title); a logo that fails becomes its badge (wirePictures)
  const logoImg = (key, name, label, badge, head) => {
    const u = logoUrl(key, name), ini = badge && state.logos ? initials(label || name || key, head ? 6 : 1) : "";
    if (u) return `<img class="tl" src="${esc(u)}" alt="" loading="lazy" referrerpolicy="no-referrer" data-ini="${esc(ini)}">`;
    return ini ? `<i class="tl lini">${esc(ini)}</i>` : "";
  };
  // the same badge for the WebGL node: white bubble ringed with the role color, the name or initials in the role ink
  function composeBadge(text, ring, ink) {
    try {
      const S = 256, C = S / 2, RING = 22, c = document.createElement("canvas");
      c.width = c.height = S;
      const g = c.getContext("2d"), font = (px) => `700 ${px}px 'Nunito Sans', system-ui, sans-serif`;
      g.fillStyle = ring; g.beginPath(); g.arc(C, C, C, 0, Math.PI * 2); g.fill();
      g.fillStyle = "#FFFFFF"; g.beginPath(); g.arc(C, C, C - RING, 0, Math.PI * 2); g.fill();
      let px = 104; g.font = font(px);
      const room = 2 * (C - RING - 16), w = g.measureText(text).width;
      if (w > room) { px = Math.floor((px * room) / w); g.font = font(px); }
      g.fillStyle = ink; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(text, C, C + px * 0.05);
      return c.toDataURL("image/png");
    } catch (e) { return null; }
  }
  // the WebGL atlas needs a CORS-clean bitmap: draw ring + white bubble + logo on a canvas; any failure keeps the plain disc
  function composeLogo(src, ring) {
    return new Promise((resolve) => {
      const im = new Image();
      im.crossOrigin = "anonymous"; im.referrerPolicy = "no-referrer"; im.decoding = "async";
      im.onload = () => {
        try {
          const S = 256, C = S / 2, RING = 22, c = document.createElement("canvas");
          c.width = c.height = S;
          const g = c.getContext("2d");
          g.fillStyle = ring; g.beginPath(); g.arc(C, C, C, 0, Math.PI * 2); g.fill();
          g.fillStyle = "#FFFFFF"; g.beginPath(); g.arc(C, C, C - RING, 0, Math.PI * 2); g.fill();
          const a = (im.naturalWidth || 1) / (im.naturalHeight || 1), R = C - RING - 14, k = Math.sqrt(1 + a * a);
          const w = (2 * R * a) / k, h = (2 * R) / k;  // largest box of the logo's ratio inside the white bubble
          g.imageSmoothingQuality = "high";
          g.drawImage(im, C - w / 2, C - h / 2, w, h);
          resolve(c.toDataURL("image/png"));
        } catch (e) { resolve(null); }
      };
      im.onerror = () => resolve(null);
      im.src = src;
    });
  }
  function loadLogos() {
    const L = LOGO();  // null when logos.json did not load: then every family that wants a picture gets its badge
    const fontReady = document.fonts && document.fonts.load ? document.fonts.load("700 64px 'Nunito Sans'").catch(() => null) : Promise.resolve();
    graph.forEachNode((id, a) => {
      if (a.kind !== "family") return;
      const ring = a.raw.ft === "retailer" ? COL.retail : a.raw.big ? COL.group : COL.brand;
      const badge = () => {
        if (!wantsBadge(a.raw)) return;
        fontReady.then(() => { const b = composeBadge(initials(a.raw.label, 6), ring, a.raw.ft === "retailer" ? "#8A5A16" : "#3E5F84"); if (b) graph.setNodeAttribute(id, "logoImg", b); });
      };
      const e = L && L.entry(id.slice(2));
      if (!e) { badge(); return; }
      graph.setNodeAttribute(id, "logoName", e.name);
      composeLogo(e.src || e.url, ring).then((url) => { if (url) graph.setNodeAttribute(id, "logoImg", url); else badge(); });
    });
    refreshPanel();
  }

  const langReady = I.ready.catch((e) => console.warn(e));
  langReady.then(() => { const l = $("loading"); if (l) l.textContent = t("galaxy.loading", { n: 40000 }); });
  Promise.all([fetch("galaxy.json").then((r) => r.json()), langReady]).then(([d]) => init(d))
    .catch((e) => { const l = $("loading"); if (l) l.textContent = t("galaxy.load_error", { err: String(e) }); });

  function paintHeader() {
    const s = data.stats;
    $("headline").innerHTML = T("galaxy.headline_html", { n: s.plants_big_and_own_label, c: s.countries_big_and_own_label });
    $("kpis").innerHTML = [
      [s.products_at_approved_plants, "galaxy.k_products"],
      [s.approved_plants, "galaxy.k_plants"],
      [s.plants_2plus_retailers, "galaxy.k_rivals"],
    ].map(([n, k]) => `<div class="kpi"><b>${fmt(n)}</b>${T(k)}</div>`).join("");
  }
  // language switch: header, legend, toggles, country labels in the graph, open panel
  function relang() {
    if (!graph) return;
    paintHeader(); buildLegend(); syncLogoToggle(); syncCountryToggle(); syncResetLabel();
    graph.forEachNode((id, a) => { if (a.kind === "country") graph.setNodeAttribute(id, "label", cname(a.raw.cc) || a.raw.label); });
    renderer.refresh({ skipIndexation: true });
    refreshPanel();
  }

  function init(d) {
    data = d;
    $("headline").removeAttribute("data-i18n");
    paintHeader();


    graph = new graphology.Graph({ type: "undirected", multi: false });
    d.nodes.forEach((n) => {
      let color, size, label = n.label, zIndex = 1;
      if (n.t === "plant") { color = COL.plant; size = 3.6 + Math.sqrt(n.n) * 0.42; label = prettyCode(n.label); }
      else if (n.t === "family") {
        if (n.ft === "retailer") { color = COL.retail; size = 4 + Math.sqrt(n.deg) * 0.95; zIndex = 3; }
        else if (n.big) { color = COL.group; size = 4 + Math.sqrt(n.deg) * 0.95; zIndex = 3; }
        else { color = COL.brand; size = 2 + Math.sqrt(n.deg) * 0.45; }
      } else { color = COL.country; size = 2.5 + Math.sqrt(n.deg) * 0.42; zIndex = 0; label = cname(n.cc) || n.label; }
      const isPlant = n.t === "plant";
      graph.addNode(n.id, { x: n.x * 100, y: -n.y * 100, size, color, baseColor: color, label, zIndex,
        image: isPlant ? PLANT_IMG : null, logoImg: null,
        kind: n.t, raw: n, forceLabel: n.t === "family" && n.known && n.deg >= 20 });
    });
    d.edges.forEach(([a, b, w]) => {
      if (!graph.hasNode(a) || !graph.hasNode(b) || graph.hasEdge(a, b)) return;
      const t = graph.getNodeAttribute(b, "raw");
      let rgb = EDGE_RGB.country, alpha = 0.12, quiet = true;
      if (t.t === "family") { quiet = !t.known; [rgb, alpha] = t.ft === "retailer" ? [EDGE_RGB.retail, 0.09] : t.big ? [EDGE_RGB.group, 0.14] : [EDGE_RGB.brand, 0.12]; }
      graph.addEdge(a, b, { weight: Math.log2(1 + w), size: 0.2 + Math.min(1.2, Math.log2(1 + w) * 0.15), color: pm(rgb, alpha), rgb, kind: t.t, quiet });
    });

    // ForceAtlas2: precomputed by scripts/galaxy/layout_galaxy.js; fallback computed in the browser
    const FA2 = graphologyLibrary.layoutForceAtlas2;
    const precomputed = d.layout === "fa2-precomputed";
    const settings = Object.assign(FA2.inferSettings(graph), { barnesHutOptimize: true, outboundAttractionDistribution: true,
      gravity: 1, scalingRatio: 4, slowDown: 5, edgeWeightInfluence: 1 });
    if (!precomputed) FA2.assign(graph, { iterations: 400, settings, getEdgeWeight: "weight" });
    // keep the layout as computed; phones may show it a quarter turn round (orient)
    graph.updateEachNodeAttributes((id, a) => Object.assign(a, { ox: a.x, oy: a.y }));
    phone.rotated = wantRotation();
    if (phone.rotated) orient();

    // One program for every node (Sigma.rendering.createNodeImageProgram ships inside the sigma 3.0.2 UMD build,
    // no extra dependency): "background" mode draws the node color disc, and on top the node's image when it has one
    // (plants: pre-drawn factory badge; brand families: logo bubble composed on a canvas from Wikimedia Commons).
    const R = Sigma.rendering;
    const NodeBadgeProgram = R.createNodeImageProgram({ drawingMode: "background", keepWithinCircle: true,
      correctCentering: false, padding: 0, size: { mode: "force", value: 256 } });

    renderer = new Sigma(graph, $("sigma"), {
      defaultNodeType: "disc", nodeProgramClasses: { disc: NodeBadgeProgram },
      renderEdgeLabels: false, labelColor: { color: "#2F3A2F" }, labelFont: "'Nunito Sans', sans-serif", labelSize: 12,
      labelWeight: "700", labelDensity: 0.35, labelGridCellSize: 110, labelRenderedSizeThreshold: 9,
      zIndex: true, minCameraRatio: 0.03, maxCameraRatio: 3, defaultEdgeColor: pm(EDGE_RGB.country, 0.10),
      defaultDrawNodeHover: drawHover, nodeReducer, edgeReducer, stagePadding: 40,
    });
    phone.defaultLabel = renderer.getSetting("defaultDrawNodeLabel");
    renderer.on("beforeRender", () => { phone.labels = []; });
    renderer.on("afterRender", () => { if (isPhone() && phone.ctx) placeLabels(phone.ctx); phone.labels = []; });
    applyPhoneSettings();
    if (isPhone()) home(0);
    setTimeout(afterLayout, 50);
    $("loading").remove();

    // a finger has no hover: on touch, the tap selects and nothing stays highlighted once the panel closes
    renderer.on("enterNode", ({ node }) => { if (phone.touch) return; state.hovered = node; renderer.refresh({ skipIndexation: true }); });
    renderer.on("leaveNode", () => { state.hovered = null; renderer.refresh({ skipIndexation: true }); });
    // the click that ends a node drag (wireDrag) does not open the panel
    renderer.on("clickNode", ({ node }) => { if (drag.moved) { drag.moved = false; return; } select(node, false); });
    renderer.on("clickStage", () => { closePanel(); closeLegend(); closeFoot(); });

    buildLegend();
    buildSearch();
    wireControls();
    wirePhone();
    wirePictures();
    wireDrag();
    (window.SPLogos ? window.SPLogos.ready : Promise.resolve()).then(loadLogos);
    loadFlags();
    I.on(relang);
  }

  function afterLayout() {
    // the hash lets a demo or a screenshot open a given view: #focus=lidl, #plant=FR-56-094-004, #mode=retailers
    const h = new URLSearchParams(location.hash.slice(1));
    if (h.get("mode")) setMode(h.get("mode"));
    if (h.get("focus")) setFocus(h.get("focus"));
    if (h.get("plant")) select("p:" + h.get("plant"), true);
    if (h.get("family")) select("f:" + h.get("family"), true);
  }

  // ---------------------------------------------------------------- reducers
  function activeSet() {
    if (state.hovered) {
      const s = new Set(graph.neighbors(state.hovered)); s.add(state.hovered); return s;
    }
    if (state.selected) {
      const s = new Set(graph.neighbors(state.selected)); s.add(state.selected); return s;
    }
    return state.focusSet;
  }
  function modeAllows(node, a) {
    if (!state.countries && a.kind === "country") return false;
    if (state.mode === "retailers") return a.kind === "plant" ? a.raw.nr > 0 : a.kind === "family" && a.raw.ft === "retailer";
    if (state.mode === "big") return a.kind === "plant" ? a.raw.nb > 0 : a.kind === "family" && a.raw.big;
    return true;
  }
  function nodeReducer(node, a) {
    const res = Object.assign({}, a);
    const act = activeSet();
    if (!state.countries && a.kind === "country") { res.hidden = true; return res; }
    let dim = false;
    if (act) {
      if (!act.has(node)) { res.color = COL.dim; res.label = ""; res.zIndex = 0; res.forceLabel = false; dim = true; }
      else { res.zIndex = 5; res.forceLabel = (a.kind === "family" && a.raw.known) || node === state.focusId || (a.kind === "plant" && act.size < 40); if (!res.forceLabel && a.kind === "family") res.label = ""; }
    } else if (!modeAllows(node, a)) { res.color = COL.dim; res.label = ""; res.forceLabel = false; res.zIndex = 0; dim = true; }
    // dimmed plants keep a faint factory, barely above the dim disc, so the shape stays but does not compete
    if (a.kind === "plant" && dim) res.image = PLANT_IMG_DIM;
    // brand families with a Wikidata logo: small white bubble ringed with their role color, a touch larger than the disc
    if (a.kind === "family") {
      if (state.logos && a.logoImg && !dim) { res.image = a.logoImg; res.size = a.size * 1.12 + 2.2; }
      else res.image = null;
      if (node === state.focusId) res.size = Math.max(res.size, 15);  // the focused family stays readable
    }
    // countries: their flag, a touch larger than the plain disc (dimmed: the plain disc again)
    if (a.kind === "country") {
      if (a.flagImg && !dim) { res.image = a.flagImg; res.color = "rgba(255,255,255,0)"; res.size = a.size * 1.3 + 3; }
      else res.image = null;
    }
    if (node === state.hovered || node === state.selected) { res.highlighted = true; res.forceLabel = true; res.zIndex = 6; }
    return res;
  }
  function edgeReducer(edge, a) {
    const res = Object.assign({}, a);
    const [s, t] = graph.extremities(edge);
    const center = state.hovered || state.selected;
    if (center) {
      if (s !== center && t !== center) res.hidden = true;
      else { res.color = pm(a.rgb, a.kind === "country" ? 0.55 : 0.75); res.size = a.size * 1.6; }
      return res;
    }
    if (!state.countries && a.kind === "country") { res.hidden = true; return res; }
    if (state.focusSet) {
      if (!(state.focusSet.has(s) && state.focusSet.has(t)) || a.kind === "country") res.hidden = true;
      else if (s === state.focusId || t === state.focusId) res.color = pm(a.rgb, 0.5);
      else if (a.quiet) res.hidden = true;
      else res.color = pm(a.rgb, 0.07);
      return res;
    }
    if (a.quiet) { res.hidden = true; return res; }
    if (state.mode !== "all") {
      const ok = graph.getNodeAttribute(t, "kind") === "family" && modeAllows(t, graph.getNodeAttributes(t));
      if (!ok) res.hidden = true; else res.color = pm(a.rgb, 0.22);
    }
    return res;
  }
  function drawHover(ctx, d, settings) {
    // after a tap sigma keeps the touched node as "hovered": on touch only the selected node gets its tag
    if (phone.touch && !d.highlighted) return;
    const size = settings.labelSize, font = settings.labelFont, weight = settings.labelWeight;
    ctx.font = `${weight} ${size + 1}px ${font}`;
    const label = d.label || "";
    const w = ctx.measureText(label).width + 14, h = size + 12;
    // phones: a tag that would run off the right edge goes on the left of the node
    const left = isPhone() && d.x + d.size + 4 + w > renderer.getDimensions().width - 4;
    const bx = left ? d.x - d.size - 4 - w : d.x + d.size + 4;
    ctx.shadowColor = "rgba(47,58,47,0.16)"; ctx.shadowBlur = 8; ctx.shadowOffsetY = 2;
    ctx.fillStyle = "#FFFFFF"; ctx.strokeStyle = d.color; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.roundRect(bx, d.y - h / 2, w, h, 6); ctx.fill();
    ctx.shadowColor = "transparent"; ctx.shadowBlur = 0; ctx.shadowOffsetY = 0; ctx.stroke();
    ctx.beginPath(); ctx.arc(d.x, d.y, d.size + 2.5, 0, Math.PI * 2); ctx.strokeStyle = "#2F3A2F"; ctx.lineWidth = 2; ctx.stroke();
    ctx.fillStyle = "#2F3A2F"; ctx.fillText(label, bx + 7, d.y + size / 3 + 1);
  }

  // ---------------------------------------------------------------- phone labels
  // sigma hands every candidate label to collectLabel; after the frame they are drawn by priority (the selected or
  // focused node, then the families sigma forces, then the rest by size), each one only where it overlaps no other
  // label and stays inside the free band. Plant codes wait for a zoom or a selection: at full view they only add noise.
  function collectLabel(ctx, d) { if (d.label) { phone.ctx = ctx; phone.labels.push(d); } }
  function labelRank(d) {
    const a = graph.getNodeAttributes(d.key);
    if (d.key === state.selected || d.key === state.focusId) return 1e7;
    const deg = (a.raw && a.raw.deg) || 0;
    if (a.kind === "family") return (d.forceLabel ? 1e6 : 1e5) + deg * 10 + d.size;
    if (a.kind === "country") return 1e4 + d.size;
    return d.size;
  }
  function placeLabels(ctx) {
    const { width: W } = renderer.getDimensions();
    const b = band();
    const act = activeSet();
    const closeUp = renderer.getCamera().ratio < 0.45;
    const items = phone.labels.filter((d) => graph.getNodeAttribute(d.key, "kind") !== "plant" || closeUp || (act && act.has(d.key)))
      .map((d) => [labelRank(d), d]).sort((x, y) => y[0] - x[0]);
    const placed = [], h = PHONE_LABEL + 4, MAX = 28;
    ctx.save();
    ctx.font = `700 ${PHONE_LABEL}px 'Nunito Sans', sans-serif`;
    ctx.textBaseline = "middle"; ctx.lineJoin = "round";
    for (const [, d] of items) {
      if (placed.length >= MAX) break;
      const w = ctx.measureText(d.label).width, g = d.size + 4;
      const spots = [[d.x + g, d.y - h / 2], [d.x - g - w, d.y - h / 2], [d.x - w / 2, d.y + d.size + 3], [d.x - w / 2, d.y - d.size - 3 - h]];
      for (const [x, y] of spots) {
        if (x < 4 || x + w > W - 4 || y < b.top + 2 || y + h > b.bottom - 2) continue;
        const r = [x - 3, y, x + w + 3, y + h];
        if (placed.some((q) => r[0] < q[2] && q[0] < r[2] && r[1] < q[3] && q[1] < r[3])) continue;
        placed.push(r);
        ctx.lineWidth = 4.5; ctx.strokeStyle = "rgba(247,248,244,0.94)"; ctx.strokeText(d.label, x, y + h / 2);
        ctx.fillStyle = "#2F3A2F"; ctx.fillText(d.label, x, y + h / 2);
        break;
      }
    }
    ctx.restore();
  }
  function applyPhoneSettings() {
    const on = isPhone();
    renderer.setSetting("labelSize", on ? PHONE_LABEL : 12);
    renderer.setSetting("defaultDrawNodeLabel", on ? collectLabel : phone.defaultLabel);
  }

  // ---------------------------------------------------------------- camera
  function fitNodes(nodes, duration) {
    if (isPhone()) { frameNodes(nodes, duration || 700); return; }
    const pts = nodes.map((n) => renderer.getNodeDisplayData(n)).filter(Boolean);
    if (!pts.length) return;
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    pts.forEach((p) => { x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x); y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y); });
    const ratio = Math.max(0.08, Math.min(1.1, Math.max(x1 - x0, y1 - y0) * 1.35));
    renderer.getCamera().animate({ x: (x0 + x1) / 2, y: (y0 + y1) / 2, ratio }, { duration: duration || 700 });
  }
  function zoomTo(node) {
    const p = renderer.getNodeDisplayData(node);
    if (!p) return;
    if (isPhone()) { cameraAt(p, 0.3, 700); return; }
    renderer.getCamera().animate({ x: p.x, y: p.y, ratio: 0.22 }, { duration: 700 });
  }
  // the whole graph: the default camera on a desktop, the free band on a phone
  function home(duration) {
    if (!isPhone()) { renderer.getCamera().animate({ x: 0.5, y: 0.5, ratio: 1 }, { duration }); return; }
    const ids = [];
    graph.forEachNode((id, a) => { if (state.countries || a.kind !== "country") ids.push(id); });
    frameNodes(ids, duration, 26);
    phone.atHome = true;  // until the visitor or a selection moves the camera
  }

  // ---------------------------------------------------------------- phone framing
  // the free band, in stage pixels: under the header (or under the menu row while a sheet is open), above the dock or the sheet
  function measureBand() {
    const st = $("sigma").getBoundingClientRect();
    const head = document.querySelector(".top");
    const open = !$("panel").hidden;
    let top = 0;
    head.querySelectorAll(".gl-row, h1, .kpis").forEach((el) => { const r = el.getBoundingClientRect(); if (r.height) top = Math.max(top, r.bottom); });
    const lowEl = open ? $("panel") : document.querySelector(".controls");
    const bottom = lowEl.getBoundingClientRect().top;
    phone.band = { top: top + 4 - st.top, bottom: bottom - 4 - st.top };
    document.documentElement.style.setProperty("--gl-dock", Math.round(innerHeight - document.querySelector(".controls").getBoundingClientRect().top + 8) + "px");
    return phone.band;
  }
  function band() { return phone.band || measureBand(); }
  // turn the layout when that makes it larger in the band (the layout is about 1.4 times wider than tall)
  function wantRotation() {
    if (!isPhone()) return false;
    const b = measureBand(), bw = $("sigma").clientWidth - 52, bh = b.bottom - b.top - 52;
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    graph.forEachNode((id, a) => { x0 = Math.min(x0, a.ox); x1 = Math.max(x1, a.ox); y0 = Math.min(y0, a.oy); y1 = Math.max(y1, a.oy); });
    const gw = x1 - x0 || 1, gh = y1 - y0 || 1;
    return Math.min(bw / gh, bh / gw) >= Math.min(bw / gw, bh / gh);
  }
  // a quarter turn when the band is portrait: the layout is wider than tall, the phone the other way round
  function orient() {
    const r = phone.rotated;
    graph.updateEachNodeAttributes((id, a) => Object.assign(a, { x: r ? a.oy : a.ox, y: r ? -a.ox : a.oy }), { attributes: ["x", "y"] });
  }
  // put a framed-graph point at the centre of the band, at the given ratio
  function cameraAt(c, ratio, duration) {
    const cam = renderer.getCamera(), st = cam.getState();
    const b = band(), { height: H } = renderer.getDimensions();
    const o = renderer.viewportToFramedGraph({ x: 0, y: 0 }), ux = renderer.viewportToFramedGraph({ x: 1, y: 0 }), uy = renderer.viewportToFramedGraph({ x: 0, y: 1 });
    const k = ratio / st.ratio, dy = (b.top + b.bottom) / 2 - H / 2;
    const next = { x: c.x - k * dy * (uy.x - o.x), y: c.y - k * dy * (uy.y - o.y), ratio };
    phone.atHome = false;
    if (duration) cam.animate(next, { duration }); else cam.setState(next);
  }
  // fit nodes inside the band (phones); pad leaves room for the node discs
  function frameNodes(nodes, duration, pad) {
    const cam = renderer.getCamera(), st = cam.getState();
    const pts = nodes.map((n) => renderer.getNodeDisplayData(n)).filter(Boolean)
      .map((p) => renderer.framedGraphToViewport(p, { cameraState: st }));
    if (!pts.length) return;
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    pts.forEach((p) => { x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x); y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y); });
    const b = band(), { width: W } = renderer.getDimensions(), m = pad || 30;
    const k = Math.max((x1 - x0) / Math.max(40, W - 2 * m), (y1 - y0) / Math.max(40, b.bottom - b.top - 2 * m));
    const ratio = Math.min(renderer.getSetting("maxCameraRatio"), Math.max(0.06, st.ratio * k));
    cameraAt(renderer.viewportToFramedGraph({ x: (x0 + x1) / 2, y: (y0 + y1) / 2 }), ratio, duration);
  }

  // ---------------------------------------------------------------- modes and focus
  function setMode(mode) {
    if (mode === "logos") {
      state.logos = !state.logos; savePref(state.logos); syncLogoToggle();
      renderer.refresh({ skipIndexation: true }); refreshPanel(); return;
    }
    if (mode === "countries") {
      state.countries = !state.countries;
      syncCountryToggle();
      renderer.refresh({ skipIndexation: true }); return;
    }
    state.mode = mode; clearFocus(false);
    document.querySelectorAll("#modes button[data-mode]").forEach((b) => b.classList.toggle("on", b.dataset.mode === mode));
    renderer.refresh({ skipIndexation: true });
    home(600);
  }
  function clearFocus(refresh) {
    state.focus = null; state.focusSet = null; state.focusId = null;
    document.querySelectorAll(".showme button").forEach((b) => b.classList.remove("on"));
    if (refresh !== false) renderer.refresh({ skipIndexation: true });
  }
  function setFocus(key) {
    const id = "f:" + key;
    if (!graph.hasNode(id)) return;
    if (state.focus === key) { clearFocus(); closePanel(); home(600); return; }
    state.mode = "all";
    document.querySelectorAll("#modes button[data-mode]").forEach((b) => b.classList.toggle("on", b.dataset.mode === "all"));
    // the family, its plants, and every other family those plants also make for
    const set = new Set([id]);
    graph.forEachNeighbor(id, (p, pa) => {
      if (pa.kind !== "plant") return;
      set.add(p);
      graph.forEachNeighbor(p, (f, fa) => { if (fa.kind === "family") set.add(f); });
    });
    state.focus = key; state.focusSet = set; state.focusId = id; state.selected = null;
    document.querySelectorAll(".showme button").forEach((b) => b.classList.toggle("on", b.dataset.focus === key));
    renderer.refresh({ skipIndexation: true });
    showFamily(id);  // the panel first: on a phone the bottom sheet sets the room left for the graph
    fitNodes([...set].filter((n) => graph.getNodeAttribute(n, "kind") === "plant").concat([id]));
  }

  // ---------------------------------------------------------------- panel
  function select(node, zoom) {
    if (!graph.hasNode(node)) return;
    state.selected = node; state.hovered = null;
    const a = graph.getNodeAttributes(node);
    if (a.kind === "plant") showPlant(node); else if (a.kind === "family") showFamily(node); else showCountry(node);
    renderer.refresh({ skipIndexation: true });
    if (zoom) {
      if (a.kind === "plant") fitNodes([node].concat(graph.neighbors(node).filter((n) => graph.getNodeAttribute(n, "kind") === "family" && graph.getNodeAttribute(n, "raw").known)));
      else zoomTo(node);
    } else if (isPhone()) {
      // a tap: the node slides into the band left above the sheet, same zoom
      const p = renderer.getNodeDisplayData(node);
      if (p) cameraAt(p, renderer.getCamera().ratio, 450);
    }
  }
  function closePanel() {
    // phones: what sat in the middle of the band above the sheet stays in the middle of the larger band
    let keep = null;
    if (renderer && isPhone() && !$("panel").hidden) {
      const b = measureBand();
      keep = renderer.viewportToFramedGraph({ x: renderer.getDimensions().width / 2, y: (b.top + b.bottom) / 2 });
    }
    state.selected = null; $("panel").hidden = true;
    document.body.classList.remove("gl-sheet"); phone.band = null;
    renderer && renderer.refresh({ skipIndexation: true });
    if (keep) cameraAt(keep, renderer.getCamera().ratio, 350);
  }
  function openPanel(html) {
    $("pbody").innerHTML = html; $("panel").hidden = false; $("panel").scrollTop = 0;
    document.body.classList.add("gl-sheet"); phone.band = null;
    closeLegend(); closeFoot();
  }
  // re-render the open panel (logos loaded or toggled) without moving the camera
  function refreshPanel() {
    if ($("panel").hidden) return;
    const keep = $("panel").scrollTop;
    const node = state.selected || state.focusId;
    if (!node || !graph.hasNode(node)) return;
    const k = graph.getNodeAttribute(node, "kind");
    if (k === "plant") showPlant(node); else if (k === "family") showFamily(node); else showCountry(node);
    $("panel").scrollTop = keep;
  }
  function syncLogoToggle() {
    const b = $("ltoggle");
    if (b) { b.textContent = t(state.logos ? "galaxy.logos_on" : "galaxy.logos_off"); b.classList.toggle("ghost", !state.logos); b.setAttribute("aria-pressed", String(state.logos)); }
  }

  function syncCountryToggle() {
    const b = $("ctoggle");
    if (b) b.textContent = t(state.countries ? "galaxy.countries_on" : "galaxy.countries_off");
  }

  function famTag(f) {
    const [name, type, w, key] = f;
    const r = key && graph.hasNode("f:" + key) ? graph.getNodeAttribute("f:" + key, "raw") : null;
    const big = r && r.big;
    const cls = type === "retailer" ? "retailer" : big ? "big" : "";
    return `<span class="tag ${cls}" ${key ? `data-node="f:${esc(key)}"` : ""}>${logoImg(key, key ? null : name, name, wantsBadge(r || { ft: type }))}${esc(name)}<small>${w}</small></span>`;
  }
  function showPlant(node) {
    const n = graph.getNodeAttribute(node, "raw");
    const ret = n.fams.filter((f) => f[1] === "retailer");
    const oth = n.fams.filter((f) => f[1] !== "retailer");
    const thumbs = n.imgs.map((i) => `<figure><img loading="lazy" src="${esc(i.img)}" alt="${esc(i.name)}" onerror="spFail(this)"><figcaption title="${esc(i.brand)} ${esc(i.name)}">${esc(i.brand || i.name)}</figcaption></figure>`).join("");
    openPanel(`<div class="kind">${T("galaxy.p_kind")}</div>
      <div class="phead">${factoryBadge(graph.getNodeAttribute(node, "baseColor"), "lg")}<div>
      <h2>${esc(prettyCode(n.label))} CE</h2>
      <div class="sub">${flagImg(n.cc)}${esc(cname(n.cc))}</div></div></div>
      <div class="nums"><div><b>${fmt(n.n)}</b><small>${lbl(n.n, "products")}</small></div><div><b>${fmt(n.nf)}</b><small>${lbl(n.nf, "families")}</small></div><div><b>${fmt(n.nc)}</b><small>${lbl(n.nc, "countries_sale")}</small></div></div>
      ${thumbs ? `<div class="thumbs">${thumbs}</div>` : ""}
      ${ret.length ? `<h3>${T("galaxy.own_labels_h", { n: ret.length })}</h3><div class="tags">${ret.map(famTag).join("")}</div>` : ""}
      ${oth.length ? `<h3>${T("galaxy.brands_h", { n: n.nf - ret.length })}</h3><div class="tags">${oth.slice(0, 24).map(famTag).join("")}${n.nf - ret.length > 24 ? `<span class="tag">${T("galaxy.more", { n: n.nf - ret.length - 24 })}</span>` : ""}</div>` : ""}
      <h3>${T("galaxy.sold_in")}</h3><div class="tags">${n.ctry.slice(0, 30).map(([c, w]) => `<span class="tag ctry" data-node="c:${esc(c)}">${flagImg(c)}${esc(cname(c))}<small>${fmt(w)}</small></span>`).join("")}</div>
      <a class="open" href="/#plant/${encodeURIComponent(n.label)}">${T("galaxy.open_plant")}</a>`);
    wireTags();
  }
  function showFamily(node) {
    const n = graph.getNodeAttribute(node, "raw");
    const plants = graph.neighbors(node).filter((p) => graph.getNodeAttribute(p, "kind") === "plant")
      .map((p) => [p, graph.getEdgeAttribute(p, node, "weight"), graph.getNodeAttribute(p, "raw")])
      .sort((a, b) => b[2].nf - a[2].nf);
    const others = new Map();
    plants.forEach(([p]) => graph.forEachNeighbor(p, (f, fa) => { if (fa.kind === "family" && f !== node) others.set(f, (others.get(f) || 0) + 1); }));
    const topOthers = [...others.entries()].filter(([f]) => graph.getNodeAttribute(f, "raw").known).sort((a, b) => b[1] - a[1]).slice(0, 14);
    const ccs = new Set(plants.map(([, , r]) => r.cc));
    const kind = T(n.ft === "retailer" ? "galaxy.k_own" : n.big ? "galaxy.k_group" : "galaxy.k_brand");
    const role = n.ft === "retailer" ? "retailer" : n.big ? "big" : "brand";
    const bubble = logoImg(node.slice(2), null, n.label, wantsBadge(n), true);
    openPanel(`<div class="kind">${kind}</div>
      <div class="fhead">${bubble ? `<span class="lbub ${role}">${bubble}</span>` : ""}<h2>${esc(n.label)}</h2></div>
      <div class="sub">${T("galaxy.made_in", { k: plants.length, n: data.stats.galaxy_plants, countries: I.raw(cnt(ccs.size, "countries")) })}</div>
      <div class="nums"><div><b>${fmt(plants.length)}</b><small>${lbl(plants.length, "plants")}</small></div><div><b>${fmt(n.n)}</b><small>${lbl(n.n, "products")}</small></div><div><b>${fmt(others.size)}</b><small>${esc(t("galaxy.others", { n: others.size }))}</small></div></div>
      ${topOthers.length ? `<h3>${T("galaxy.also_for")}</h3><div class="tags">${topOthers.map(([f, c]) => { const r = graph.getNodeAttribute(f, "raw"); return `<span class="tag ${r.ft === "retailer" ? "retailer" : r.big ? "big" : ""}" data-node="${esc(f)}">${logoImg(f.slice(2), null, r.label, wantsBadge(r))}${esc(r.label)}<small>${c}</small></span>`; }).join("")}</div>` : ""}
      <h3>${T("galaxy.plants_h")}</h3><ul class="plist">${plants.slice(0, 40).map(([p, , r]) => `<li data-node="${esc(p)}"><b class="plc">${flagImg(r.cc)}${esc(prettyCode(r.label))}</b><span>${cnt(r.nf, "fams")} · ${cnt(r.nc, "countries")}</span></li>`).join("")}</ul>
      <a class="open" href="/#/brand/${encodeURIComponent(node.slice(2))}">${T("galaxy.open_brand")}</a>`);
    wireTags();
  }
  function showCountry(node) {
    const n = graph.getNodeAttribute(node, "raw");
    const plants = graph.neighbors(node).map((p) => graph.getNodeAttribute(p, "raw")).sort((a, b) => b.nf - a.nf);
    openPanel(`<div class="kind">${T("galaxy.c_kind")}</div><h2>${flagImg(n.cc)}${esc(cname(n.cc) || n.label)}</h2>
      <div class="sub">${T("galaxy.c_sub", { n: plants.length })}</div>
      <ul class="plist">${plants.slice(0, 40).map((r) => `<li data-node="${esc(r.id)}">${esc(prettyCode(r.label))}<span>${cnt(r.nf, "fams")}</span></li>`).join("")}</ul>`);
    wireTags();
  }
  function wireTags() {
    $("pbody").querySelectorAll("[data-node]").forEach((el) => el.addEventListener("click", () => select(el.dataset.node, true)));
  }

  // ---------------------------------------------------------------- legend, search, controls
  function buildLegend() {
    $("legend").innerHTML = `<h4>${T("galaxy.l_plants")}</h4><div class="lp wide">${factoryBadge(COL.plant)}${T("galaxy.l_plant")}</div>
      <h4>${T("galaxy.l_families")}</h4><div class="big"><i style="background:${COL.retail}"></i>${T("galaxy.l_own")}</div><div class="big"><i style="background:${COL.group}"></i>${T("galaxy.l_group")}</div>
      <div><i style="background:${COL.brand}"></i>${T("galaxy.l_other")}</div><div><i class="lflag"></i>${T("galaxy.l_country")}</div>`;
    const w = $("legendword");
    if (w) w.textContent = legendWord();
    placeToggles();
  }
  // phones: the two display toggles (countries, logos) live in the legend card, the chip row keeps the three views
  function placeToggles() {
    // kept by reference: rebuilding the legend (language switch) detaches them from the page
    if (!phone.togs) phone.togs = [$("ctoggle"), $("ltoggle")];
    const [c, l] = phone.togs;
    if (!c || !l) return;
    if (isPhone()) {
      let box = $("legend").querySelector(".ltogs");
      if (!box) { box = document.createElement("div"); box.className = "ltogs"; $("legend").appendChild(box); }
      box.append(c, l);
    } else if (c.parentNode !== $("modes")) { $("modes").append(c, l); }
  }
  // phones: the legend folds behind a button in the dock, the credits behind a link in the footer
  function closeFoot() {
    const f = document.querySelector(".foot"), b = $("footmore");
    if (f) f.classList.remove("is-open");
    if (b) b.setAttribute("aria-expanded", "false");
  }
  function closeLegend() {
    const b = $("legendbtn");
    $("legend").classList.remove("is-open");
    if (b) b.setAttribute("aria-expanded", "false");
  }
  function wirePhone() {
    const lb = $("legendbtn"), fm = $("footmore"), foot = document.querySelector(".foot");
    if (lb) lb.addEventListener("click", () => {
      const open = !$("legend").classList.contains("is-open");
      if (open) measureBand();
      $("legend").classList.toggle("is-open", open); lb.setAttribute("aria-expanded", String(open));
    });
    $("q").addEventListener("focus", () => { closeLegend(); closeFoot(); });
    if (fm) fm.addEventListener("click", () => {
      const open = !foot.classList.contains("is-open");
      foot.classList.toggle("is-open", open); fm.setAttribute("aria-expanded", String(open));
    });
    document.addEventListener("pointerdown", (e) => { phone.touch = e.pointerType === "touch"; }, { capture: true, passive: true });
    document.addEventListener("pointermove", (e) => { if (e.pointerType === "mouse") phone.touch = false; }, { capture: true, passive: true });
    // a finger or a wheel on the stage: the visitor drives the camera, a later resize leaves it where it is
    ["pointerdown", "wheel"].forEach((e) => $("sigma").addEventListener(e, () => { phone.atHome = false; }, { passive: true }));
    let wasPhone = isPhone(), timer = 0;
    const relayout = () => {
      phone.band = null;
      if (!isPhone() && !wasPhone) return;
      const switched = isPhone() !== wasPhone;
      if (switched) { wasPhone = isPhone(); applyPhoneSettings(); closeLegend(); placeToggles(); }
      // once the visitor drives the camera (or types: the keyboard shrinks the screen), the layout stays put
      if (!switched && (!phone.atHome || document.activeElement === $("q"))) return;
      const rot = wantRotation();
      if (rot !== phone.rotated) { phone.rotated = rot; orient(); renderer.refresh(); }
      home(0);
    };
    const later = () => { clearTimeout(timer); timer = setTimeout(relayout, 120); };
    window.addEventListener("resize", later);
    // the header grows when the fonts arrive or the language changes, the dock when it wraps: the band follows
    if (window.ResizeObserver) {
      const ro = new ResizeObserver(() => { if (isPhone()) later(); });
      [document.querySelector(".top"), document.querySelector(".controls")].forEach((el) => el && ro.observe(el));
    }
  }
  function buildSearch() {
    const opts = [];
    graph.forEachNode((id, a) => { if (a.kind !== "country") opts.push(`<option value="${esc(a.kind === "plant" ? prettyCode(a.raw.label) : a.label)}">`); });
    $("names").innerHTML = opts.join("");
    const norm = (s) => s.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]/g, "");
    const index = [];
    graph.forEachNode((id, a) => index.push([id, norm(a.kind === "plant" ? a.raw.label : a.label), a]));
    function find(q) {
      const k = norm(q).replace(/(ce|ec|eg)$/, "");
      if (!k) return null;
      let best = index.find(([, s]) => s === k);
      if (!best) best = index.filter(([, s]) => s.startsWith(k)).sort((a, b) => (b[2].raw.deg || b[2].raw.nf || 0) - (a[2].raw.deg || a[2].raw.nf || 0))[0];
      if (!best) best = index.find(([, s]) => s.includes(k));
      return best ? best[0] : null;
    }
    let pending = null;
    const go = () => {
      const id = find($("q").value);
      if (!id || id === pending) return;
      // phones: drop the keyboard first (the blur also fires "change", hence pending), then frame the result in the screen it leaves
      if (isPhone() && document.activeElement === $("q")) {
        pending = id; $("q").blur();
        setTimeout(() => { pending = null; clearFocus(false); select(id, true); }, 350);
        return;
      }
      clearFocus(false); select(id, true);
    };
    $("q").addEventListener("change", go);
    $("q").addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
  }
  function wireControls() {
    // by attribute, not under #modes: on phones the countries and logos toggles sit in the legend card
    document.querySelectorAll("button[data-mode]").forEach((b) => b.addEventListener("click", () => setMode(b.dataset.mode)));
    syncLogoToggle(); syncCountryToggle();
    document.querySelectorAll(".showme button").forEach((b) => b.addEventListener("click", () => setFocus(b.dataset.focus)));
    $("close").addEventListener("click", closePanel);
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") { closePanel(); clearFocus(); } });
    const rb = $("resetbtn");
    if (rb) { rb.addEventListener("click", resetView); syncResetLabel(); }
  }

  // ---------------------------------------------------------------- reset (11/12)
  function syncResetLabel() {
    const b = $("resetbtn"), w = $("resetword");
    if (!b || !w) return;
    w.textContent = resetWord();
    b.title = I.has && I.has("galaxy.reset_title") ? t("galaxy.reset_title") : resetWord();
  }
  // back to the starting view: whole graph framed as at load, nothing selected or highlighted, "Everything" with the
  // countries shown, search emptied, nodes moved by hand back in place. The logos switch is a remembered preference: kept.
  function resetView() {
    state.hovered = null; state.selected = null; state.mode = "all"; state.countries = true;
    clearFocus(false);
    document.querySelectorAll("#modes button[data-mode]").forEach((b) => b.classList.toggle("on", b.dataset.mode === "all"));
    syncCountryToggle();
    $("panel").hidden = true; document.body.classList.remove("gl-sheet"); phone.band = null;
    closeLegend(); closeFoot();
    $("q").value = "";
    if (location.hash) history.replaceState(history.state, "", location.pathname + location.search);
    if (drag.any) { drag.any = false; drag.node = null; orient(); renderer.setCustomBBox(null); renderer.refresh(); }
    else renderer.refresh({ skipIndexation: true });
    const cam = renderer.getCamera();
    if (cam.getState().angle) cam.setState({ angle: 0 });  // a two-finger turn on a touch screen
    home(600);
  }

  // ---------------------------------------------------------------- pictures that fail
  // a logo that does not load becomes its badge (data-ini) or goes away, never an empty bubble; a flag just goes away
  function wirePictures() {
    $("pbody").addEventListener("error", (e) => {
      const im = e.target;
      if (!im || im.tagName !== "IMG") return;
      if (im.classList.contains("cfl")) { im.remove(); return; }
      if (!im.classList.contains("tl")) return;
      const ini = im.dataset.ini, bub = im.closest(".lbub");
      if (ini) { const i = document.createElement("i"); i.className = "tl lini"; i.textContent = ini; im.replaceWith(i); }
      else if (bub) bub.remove(); else im.remove();
    }, true);
  }

  // ---------------------------------------------------------------- node dragging (mouse only)
  // sigma has no node dragging of its own; this is its documented recipe (downNode, moveBody, up). A finger on a node still
  // pans the graph (touch screens, phones). The frame is frozen while a node moves, so the rest of the graph stays put;
  // Reset puts every node back where the layout placed it.
  function wireDrag() {
    renderer.on("downNode", ({ node }) => {
      if (phone.touch) return;
      drag.node = node; drag.moved = false;
      if (!renderer.getCustomBBox()) renderer.setCustomBBox(renderer.getBBox());
    });
    renderer.on("moveBody", ({ event }) => {
      if (!drag.node) return;
      const p = renderer.viewportToGraph(event);
      graph.mergeNodeAttributes(drag.node, { x: p.x, y: p.y });
      drag.moved = true; drag.any = true;
      event.preventSigmaDefault(); event.original.preventDefault(); event.original.stopPropagation();
    });
    const up = () => { drag.node = null; };
    renderer.on("upNode", up); renderer.on("upStage", up);
  }
})();
