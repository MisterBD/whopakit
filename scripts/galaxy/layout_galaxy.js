// Precompute the ForceAtlas2 layout into static/galaxy/galaxy.json (x, y per node).
// Run: NODE_PATH=<dir with graphology, graphology-layout-forceatlas2, graphology-layout-noverlap> node layout_galaxy.js
const fs = require("fs"), path = require("path");
const Graph = require("graphology");
const fa2 = require("graphology-layout-forceatlas2");
const noverlap = require("graphology-layout-noverlap");
const file = path.join(__dirname, "..", "..", "static", "galaxy", "galaxy.json");
const d = JSON.parse(fs.readFileSync(file, "utf8"));
const g = new Graph({ type: "undirected" });
const byId = {};
d.nodes.forEach((n) => { byId[n.id] = n;
  const size = n.t === "plant" ? 2.2 + Math.sqrt(n.n) * 0.42 : n.t === "family" ? (n.known ? 4 + Math.sqrt(n.deg) * 0.95 : 2 + Math.sqrt(n.deg) * 0.45) : 2.5 + Math.sqrt(n.deg) * 0.42;
  g.addNode(n.id, { x: n.x * 10, y: n.y * 10, size }); });
d.edges.forEach(([a, b, w]) => {
  if (g.hasEdge(a, b)) return;
  const t = byId[b];
  // countries pull less, so the families shape the map
  const k = t.t === "country" ? 0.15 : t.known ? 1 : 0.6;
  g.addEdge(a, b, { weight: Math.log2(1 + w) * k });
});
const settings = Object.assign(fa2.inferSettings(g), { barnesHutOptimize: true, barnesHutTheta: 0.6,
  linLogMode: false, outboundAttractionDistribution: true, gravity: +(process.env.GRAV || 3), scalingRatio: +(process.env.SCALE || 25), slowDown: 5,
  edgeWeightInfluence: 1, strongGravityMode: false });
const iters = +(process.env.ITERS || 1500);
const t0 = Date.now();
fa2.assign(g, { iterations: iters, settings, getEdgeWeight: "weight" });
noverlap.assign(g, { maxIterations: 200, settings: { margin: 2, ratio: 1.1 } });
// rotate so the main axis is horizontal (screens are wide)
{ let mx = 0, my = 0, n = g.order; g.forEachNode((id, a) => { mx += a.x; my += a.y; }); mx /= n; my /= n;
  let sxx = 0, syy = 0, sxy = 0; g.forEachNode((id, a) => { const dx = a.x - mx, dy = a.y - my; sxx += dx * dx; syy += dy * dy; sxy += dx * dy; });
  const th = 0.5 * Math.atan2(2 * sxy, sxx - syy), c = Math.cos(-th), s2 = Math.sin(-th);
  g.forEachNode((id, a) => { const dx = a.x - mx, dy = a.y - my; g.mergeNodeAttributes(id, { x: dx * c - dy * s2, y: dx * s2 + dy * c }); }); }
// pull far outliers (lonely brands) back so they do not shrink the whole map
{ const r = []; g.forEachNode((id, a) => r.push(Math.hypot(a.x, a.y))); r.sort((a, b) => a - b); const lim = r[Math.floor(r.length * 0.97)];
  g.forEachNode((id, a) => { const d0 = Math.hypot(a.x, a.y); if (d0 > lim) { const k = (lim + (d0 - lim) * 0.15) / d0; g.mergeNodeAttributes(id, { x: a.x * k, y: a.y * k }); } }); }
let xs = [], ys = [];
g.forEachNode((id, a) => { xs.push(a.x); ys.push(a.y); });
const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cy = (Math.min(...ys) + Math.max(...ys)) / 2;
const sc = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)) / 2;
d.nodes.forEach((n) => { const a = g.getNodeAttributes(n.id); n.x = +((a.x - cx) / sc).toFixed(4); n.y = +((a.y - cy) / sc).toFixed(4); });
d.layout = "fa2-precomputed";
fs.writeFileSync(file, JSON.stringify(d));
console.log("layout done", iters, "iterations in", Date.now() - t0, "ms");
