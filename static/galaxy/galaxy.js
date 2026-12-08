/* Same Plant galaxy: sigma.js v3 + graphology, data from galaxy.json (scripts/galaxy/export_galaxy.py). */
(function () {
  "use strict";
  const COL = { retail: "#FF2E88", group: "#00E5C0", brand: "#2C8C86", country: "#5B6478", dim: "#141A2B", other: "#8A94AD" };
  const CC_PALETTE = ["#4D7CFF", "#FFC400", "#FF7A1A", "#9BE22D", "#A970FF", "#FF4545", "#C9D3E8", "#00A3FF"];
  const CC_NAME = { FR: "France", DE: "Germany", ES: "Spain", IT: "Italy", AT: "Austria", BE: "Belgium", NL: "Netherlands",
    PL: "Poland", GB: "United Kingdom", PT: "Portugal", CH: "Switzerland", DK: "Denmark", SE: "Sweden", IE: "Ireland",
    CZ: "Czechia", HU: "Hungary", RO: "Romania", GR: "Greece", LU: "Luxembourg", FI: "Finland", SK: "Slovakia", HR: "Croatia" };
  const fmt = (n) => n.toLocaleString("en-US");
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const prettyCode = (c) => { const p = c.split("-"); return p.length > 1 ? p[0] + " " + p.slice(1).join(".") : c; };

  let graph, renderer, data;
  const state = { hovered: null, selected: null, mode: "all", focus: null, focusSet: null, countries: true };

  fetch("galaxy.json").then((r) => r.json()).then(init).catch((e) => { $("loading").textContent = "Could not load galaxy.json: " + e; });

  function init(d) {
    data = d;
    const s = d.stats;
    $("headline").innerHTML = `<em>${fmt(s.plants_big_and_own_label)}</em> plants make products for both a big brand and a supermarket own label, sold in <em>${fmt(s.countries_big_and_own_label)}</em> countries.`;
    $("kpis").innerHTML = [
      [s.products_at_approved_plants, "products traced to their plant"],
      [s.approved_plants, "EU-approved plants"],
      [s.plants_2plus_retailers, "plants supply 2+ rival supermarket chains"],
    ].map(([n, l]) => `<div class="kpi"><b>${fmt(n)}</b>${l}</div>`).join("");

    // plant country colors: top countries in the galaxy
    const ccCount = {};
    d.nodes.forEach((n) => { if (n.t === "plant") ccCount[n.cc] = (ccCount[n.cc] || 0) + 1; });
    const topCC = Object.entries(ccCount).sort((a, b) => b[1] - a[1]).slice(0, CC_PALETTE.length).map((e) => e[0]);
    const ccColor = {}; topCC.forEach((c, i) => (ccColor[c] = CC_PALETTE[i]));

    graph = new graphology.Graph({ type: "undirected", multi: false });
    d.nodes.forEach((n) => {
      let color, size, label = n.label, zIndex = 1;
      if (n.t === "plant") { color = ccColor[n.cc] || COL.other; size = 2.2 + Math.sqrt(n.n) * 0.42; label = prettyCode(n.label); }
      else if (n.t === "family") {
        if (n.ft === "retailer") { color = COL.retail; size = 4 + Math.sqrt(n.deg) * 0.95; zIndex = 3; }
        else if (n.big) { color = COL.group; size = 4 + Math.sqrt(n.deg) * 0.95; zIndex = 3; }
        else { color = COL.brand; size = 2 + Math.sqrt(n.deg) * 0.45; }
      } else { color = COL.country; size = 2.5 + Math.sqrt(n.deg) * 0.42; zIndex = 0; }
      graph.addNode(n.id, { x: n.x * 100, y: -n.y * 100, size, color, baseColor: color, label, zIndex,
        kind: n.t, raw: n, forceLabel: n.t === "family" && n.known && n.deg >= 20 });
    });
    d.edges.forEach(([a, b, w]) => {
      if (!graph.hasNode(a) || !graph.hasNode(b) || graph.hasEdge(a, b)) return;
      const t = graph.getNodeAttribute(b, "raw");
      let color = "rgba(150,160,190,0.10)", quiet = true;
      if (t.t === "family") { quiet = !t.known; color = t.ft === "retailer" ? "rgba(255,46,136,0.028)" : t.big ? "rgba(0,229,192,0.08)" : "rgba(60,160,150,0.10)"; }
      graph.addEdge(a, b, { weight: Math.log2(1 + w), size: 0.2 + Math.min(1.2, Math.log2(1 + w) * 0.15), color, baseColor: color, kind: t.t, quiet });
    });

    // ForceAtlas2: precomputed by scripts/galaxy/layout_galaxy.js; fallback computed in the browser
    const FA2 = graphologyLibrary.layoutForceAtlas2;
    const precomputed = d.layout === "fa2-precomputed";
    const settings = Object.assign(FA2.inferSettings(graph), { barnesHutOptimize: true, outboundAttractionDistribution: true,
      gravity: 1, scalingRatio: 4, slowDown: 5, edgeWeightInfluence: 1 });
    if (!precomputed) FA2.assign(graph, { iterations: 400, settings, getEdgeWeight: "weight" });

    renderer = new Sigma(graph, $("sigma"), {
      renderEdgeLabels: false, labelColor: { color: "#E8ECF6" }, labelFont: "Inter, sans-serif", labelSize: 12,
      labelWeight: "600", labelDensity: 0.35, labelGridCellSize: 110, labelRenderedSizeThreshold: 9,
      zIndex: true, minCameraRatio: 0.03, maxCameraRatio: 3, defaultEdgeColor: "rgba(140,150,180,0.06)",
      defaultDrawNodeHover: drawHover, nodeReducer, edgeReducer, stagePadding: 40,
    });
    setTimeout(afterLayout, 50);
    $("loading").remove();

    renderer.on("enterNode", ({ node }) => { state.hovered = node; renderer.refresh({ skipIndexation: true }); });
    renderer.on("leaveNode", () => { state.hovered = null; renderer.refresh({ skipIndexation: true }); });
    renderer.on("clickNode", ({ node }) => select(node, false));
    renderer.on("clickStage", () => { closePanel(); });

    buildLegend(topCC, ccColor);
    buildSearch();
    wireControls();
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
    if (act) {
      if (!act.has(node)) { res.color = COL.dim; res.label = ""; res.zIndex = 0; res.forceLabel = false; }
      else { res.zIndex = 5; res.forceLabel = (a.kind === "family" && a.raw.known) || node === state.focusId || (a.kind === "plant" && act.size < 40); if (!res.forceLabel && a.kind === "family") res.label = ""; }
    } else if (!modeAllows(node, a)) { res.color = COL.dim; res.label = ""; res.forceLabel = false; res.zIndex = 0; }
    if (node === state.hovered || node === state.selected) { res.highlighted = true; res.forceLabel = true; res.zIndex = 6; }
    return res;
  }
  function edgeReducer(edge, a) {
    const res = Object.assign({}, a);
    const [s, t] = graph.extremities(edge);
    const center = state.hovered || state.selected;
    if (center) {
      if (s !== center && t !== center) res.hidden = true;
      else { res.color = a.kind === "country" ? "rgba(190,200,220,0.45)" : a.baseColor.replace(/0\.\d+\)$/, "0.75)"); res.size = a.size * 1.6; }
      return res;
    }
    if (!state.countries && a.kind === "country") { res.hidden = true; return res; }
    if (state.focusSet) {
      if (!(state.focusSet.has(s) && state.focusSet.has(t)) || a.kind === "country") res.hidden = true;
      else if (s === state.focusId || t === state.focusId) res.color = a.baseColor.replace(/0\.\d+\)$/, "0.5)");
      else if (a.quiet) res.hidden = true;
      else res.color = a.baseColor.replace(/0\.\d+\)$/, "0.07)");
      return res;
    }
    if (a.quiet) { res.hidden = true; return res; }
    if (state.mode !== "all") {
      const ok = graph.getNodeAttribute(t, "kind") === "family" && modeAllows(t, graph.getNodeAttributes(t));
      if (!ok) res.hidden = true; else res.color = a.baseColor.replace(/0\.\d+\)$/, "0.22)");
    }
    return res;
  }
  function drawHover(ctx, d, settings) {
    const size = settings.labelSize, font = settings.labelFont, weight = settings.labelWeight;
    ctx.font = `${weight} ${size + 1}px ${font}`;
    const label = d.label || "";
    const w = ctx.measureText(label).width + 14, h = size + 12;
    ctx.fillStyle = "rgba(7,10,20,0.92)"; ctx.strokeStyle = d.color; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.roundRect(d.x + d.size + 4, d.y - h / 2, w, h, 6); ctx.fill(); ctx.stroke();
    ctx.beginPath(); ctx.arc(d.x, d.y, d.size + 2.5, 0, Math.PI * 2); ctx.strokeStyle = "#fff"; ctx.lineWidth = 2; ctx.stroke();
    ctx.fillStyle = "#fff"; ctx.fillText(label, d.x + d.size + 11, d.y + size / 3 + 1);
  }

  // ---------------------------------------------------------------- camera
  function fitNodes(nodes, duration) {
    const pts = nodes.map((n) => renderer.getNodeDisplayData(n)).filter(Boolean);
    if (!pts.length) return;
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    pts.forEach((p) => { x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x); y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y); });
    const ratio = Math.max(0.08, Math.min(1.1, Math.max(x1 - x0, y1 - y0) * 1.35));
    renderer.getCamera().animate({ x: (x0 + x1) / 2, y: (y0 + y1) / 2, ratio }, { duration: duration || 700 });
  }
  function zoomTo(node) {
    const p = renderer.getNodeDisplayData(node);
    if (p) renderer.getCamera().animate({ x: p.x, y: p.y, ratio: 0.22 }, { duration: 700 });
  }

  // ---------------------------------------------------------------- modes and focus
  function setMode(mode) {
    if (mode === "countries") {
      state.countries = !state.countries;
      $("ctoggle").textContent = state.countries ? "Countries on" : "Countries off";
      renderer.refresh({ skipIndexation: true }); return;
    }
    state.mode = mode; clearFocus(false);
    document.querySelectorAll("#modes button[data-mode]").forEach((b) => b.classList.toggle("on", b.dataset.mode === mode));
    renderer.refresh({ skipIndexation: true });
    renderer.getCamera().animate({ x: 0.5, y: 0.5, ratio: 1 }, { duration: 600 });
  }
  function clearFocus(refresh) {
    state.focus = null; state.focusSet = null; state.focusId = null;
    document.querySelectorAll(".showme button").forEach((b) => b.classList.remove("on"));
    if (refresh !== false) renderer.refresh({ skipIndexation: true });
  }
  function setFocus(key) {
    const id = "f:" + key;
    if (!graph.hasNode(id)) return;
    if (state.focus === key) { clearFocus(); closePanel(); renderer.getCamera().animate({ x: 0.5, y: 0.5, ratio: 1 }, { duration: 600 }); return; }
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
    fitNodes([...set].filter((n) => graph.getNodeAttribute(n, "kind") === "plant").concat([id]));
    showFamily(id);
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
    }
  }
  function closePanel() {
    state.selected = null; $("panel").hidden = true;
    renderer && renderer.refresh({ skipIndexation: true });
  }
  function openPanel(html) { $("pbody").innerHTML = html; $("panel").hidden = false; $("panel").scrollTop = 0; }

  function famTag(f) {
    const [name, type, w, key] = f;
    const big = key && graph.hasNode("f:" + key) && graph.getNodeAttribute("f:" + key, "raw").big;
    const cls = type === "retailer" ? "retailer" : big ? "big" : "";
    return `<span class="tag ${cls}" ${key ? `data-node="f:${esc(key)}"` : ""}>${esc(name)}<small>${w}</small></span>`;
  }
  function showPlant(node) {
    const n = graph.getNodeAttribute(node, "raw");
    const ret = n.fams.filter((f) => f[1] === "retailer");
    const oth = n.fams.filter((f) => f[1] !== "retailer");
    const thumbs = n.imgs.map((i) => `<figure><img loading="lazy" src="${esc(i.img)}" alt="${esc(i.name)}"><figcaption title="${esc(i.brand)} ${esc(i.name)}">${esc(i.brand || i.name)}</figcaption></figure>`).join("");
    openPanel(`<div class="kind">Plant · EU health mark</div>
      <h2>${esc(prettyCode(n.label))} CE</h2>
      <div class="sub">${esc(CC_NAME[n.cc] || n.cc)}</div>
      <div class="nums"><div><b>${fmt(n.n)}</b><small>products</small></div><div><b>${n.nf}</b><small>brand families</small></div><div><b>${n.nc}</b><small>countries of sale</small></div></div>
      ${thumbs ? `<div class="thumbs">${thumbs}</div>` : ""}
      ${ret.length ? `<h3>Supermarket own labels (${ret.length})</h3><div class="tags">${ret.map(famTag).join("")}</div>` : ""}
      ${oth.length ? `<h3>Brands (${n.nf - ret.length})</h3><div class="tags">${oth.slice(0, 24).map(famTag).join("")}${n.nf - ret.length > 24 ? `<span class="tag">+${n.nf - ret.length - 24} more</span>` : ""}</div>` : ""}
      <h3>Sold in</h3><div class="tags">${n.ctry.slice(0, 30).map(([c, w]) => `<span class="tag" data-node="c:${esc(c)}">${esc(CC_NAME[c] || c)}<small>${w}</small></span>`).join("")}</div>
      <a class="open" href="/#plant/${encodeURIComponent(n.label)}">Open plant</a>`);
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
    const kind = n.ft === "retailer" ? "Supermarket own label" : n.big ? "Big brand group" : "Brand";
    openPanel(`<div class="kind">${kind}</div><h2>${esc(n.label)}</h2>
      <div class="sub">Made in ${plants.length} of the ${data.stats.galaxy_plants} most connected plants, in ${ccs.size} countries</div>
      <div class="nums"><div><b>${plants.length}</b><small>plants</small></div><div><b>${fmt(n.n)}</b><small>products</small></div><div><b>${others.size}</b><small>other families, same plants</small></div></div>
      ${topOthers.length ? `<h3>Same factories also make for</h3><div class="tags">${topOthers.map(([f, c]) => { const r = graph.getNodeAttribute(f, "raw"); return `<span class="tag ${r.ft === "retailer" ? "retailer" : r.big ? "big" : ""}" data-node="${esc(f)}">${esc(r.label)}<small>${c}</small></span>`; }).join("")}</div>` : ""}
      <h3>Plants</h3><ul class="plist">${plants.slice(0, 40).map(([p, , r]) => `<li data-node="${esc(p)}">${esc(prettyCode(r.label))}<span>${r.nf} families · ${r.nc} countries</span></li>`).join("")}</ul>`);
    wireTags();
  }
  function showCountry(node) {
    const n = graph.getNodeAttribute(node, "raw");
    const plants = graph.neighbors(node).map((p) => graph.getNodeAttribute(p, "raw")).sort((a, b) => b.nf - a.nf);
    openPanel(`<div class="kind">Country of sale</div><h2>${esc(n.label)}</h2>
      <div class="sub">Sells products from ${plants.length} of these plants</div>
      <ul class="plist">${plants.slice(0, 40).map((r) => `<li data-node="${esc(r.id)}">${esc(prettyCode(r.label))}<span>${r.nf} families</span></li>`).join("")}</ul>`);
    wireTags();
  }
  function wireTags() {
    $("pbody").querySelectorAll("[data-node]").forEach((el) => el.addEventListener("click", () => select(el.dataset.node, true)));
  }

  // ---------------------------------------------------------------- legend, search, controls
  function buildLegend(topCC, ccColor) {
    let h = `<h4>Brand families</h4><div class="big"><i style="background:${COL.retail}"></i>Supermarket own label</div><div class="big"><i style="background:${COL.group}"></i>Big brand group</div>
      <div><i style="background:${COL.brand}"></i>Other brand</div><div><i style="background:${COL.country}"></i>Country of sale</div><h4>Plants, by country</h4>`;
    topCC.forEach((c) => (h += `<div><i style="background:${ccColor[c]}"></i>${esc(CC_NAME[c] || c)}</div>`));
    h += `<div><i style="background:${COL.other}"></i>Other</div>`;
    $("legend").innerHTML = h;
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
    const go = () => { const id = find($("q").value); if (id) { clearFocus(false); select(id, true); } };
    $("q").addEventListener("change", go);
    $("q").addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
  }
  function wireControls() {
    document.querySelectorAll("#modes button[data-mode]").forEach((b) => b.addEventListener("click", () => setMode(b.dataset.mode)));
    document.querySelectorAll(".showme button").forEach((b) => b.addEventListener("click", () => setFocus(b.dataset.focus)));
    $("close").addEventListener("click", closePanel);
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") { closePanel(); clearFocus(); } });
  }
})();
