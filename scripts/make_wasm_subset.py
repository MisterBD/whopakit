"""Export a browser-sized subset of the Whopakit graph for the in-browser playground (static/play/).

Usage: python scripts/make_wasm_subset.py [store] [out]
Defaults: store/sameplant.rl -> static/play/data/whopakit-subset.json.gz
Work on a COPY of the store when the app server has it open.

Why an export and not a .rl file: @relate/relate-wasm (1.6.0) runs an in-memory store or an OPFS store; it cannot
open the bytes of a .rl file. The page builds an in-memory store from this file at startup, with UNWIND statements.

What the subset holds (a story, not a random sample):
- plants: the plants named by the 40 recalls of the home page (most sister products), the 40 approved plants with the
  most brand families ("Who really makes it?"), and FR-25-155-001 (the Morbier demo case, recall 17265);
- every product made at those plants, with its brands, brand families and countries;
- every recall that names one of those plants or recalls one of those products;
- the whole additive reference (Additive, Source, EVIDENCE) and the CONTAINS links of the subset products.
Relationships are kept only when both ends are in the subset. Product images and score details are left out to keep
the file small. Em and en dashes in texts are replaced with a hyphen, as the app does when it serves them.

The file is columnar JSON (gzip): nodes [{label, key, props, rows}], rels [{type, from, to, props, rows}].

Measured on 9 Dec 2026 (store v7, 226,478 nodes, 115 MB):
- subset: 14,973 nodes, 51,887 relationships; 3.53 MB of JSON, 0.62 MB gzipped; export about 90 s;
- in the tab (headless Chromium on the shared VPS): engine 9.5 MB (3.4 MB gzipped) about 0.1 s from localhost,
  data about 0.08 s, build about 2.8 to 3.4 s, so 2.9 to 3.6 s from a blank tab to the first query.
  Load time grows with the number of properties written: a much bigger subset would take tens of seconds.
"""
import datetime, gzip, json, os, sys, time

os.environ.setdefault("RELATE_TELEMETRY", "0")
import relate

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "store", "sameplant.rl")
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "static", "play", "data", "whopakit-subset.json.gz")
DEMO_PLANT = "FR-25-155-001"

t0 = time.time()
S = relate.connect(src, read_only=True)


def clean(v):
    if isinstance(v, (datetime.date, datetime.datetime)):
        return v.isoformat()
    if isinstance(v, str):
        return v.replace("\u2014", "-").replace("\u2013", "-")
    if isinstance(v, (list, tuple)):
        return [clean(x) for x in v]
    if isinstance(v, dict):
        return {k: clean(x) for k, x in v.items()}
    return v


def rows(q, p=None):
    return [{k: clean(r[k]) for k in r.keys()} for r in S.execute(q, p or {})]


def col(q, p=None):
    return rows(q, p)[0]["c"]


# ---------------------------------------------------------------- selection
home_recall_plants = col("""
MATCH (r:Recall)-[:AT_PLANT]->(:Plant) WHERE r.n_siblings > 0
WITH DISTINCT r ORDER BY r.n_siblings DESC, r.n_sibling_countries DESC LIMIT 40
MATCH (r)-[:AT_PLANT]->(pl:Plant) RETURN collect(DISTINCT pl.code) AS c""")
top_plants = col("""
MATCH (pl:Plant {kind: 'approved'})
WITH pl ORDER BY pl.n_families DESC, pl.n_countries DESC LIMIT 40
RETURN collect(pl.code) AS c""")
plant_codes = sorted(set(home_recall_plants) | set(top_plants) | {DEMO_PLANT})
P = {"pc": plant_codes}
product_codes = col("MATCH (pl:Plant)<-[:MADE_AT]-(p:Product) WHERE pl.code IN $pc RETURN collect(DISTINCT p.code) AS c", P)
P["codes"] = product_codes
recall_ids = col("""
MATCH (r:Recall)
WHERE EXISTS { MATCH (r)-[:AT_PLANT]->(pl:Plant) WHERE pl.code IN $pc }
   OR EXISTS { MATCH (r)-[:RECALLS]->(p:Product) WHERE p.code IN $codes }
RETURN collect(r.id) AS c""", P)
P["rids"] = recall_ids
brand_keys = col("MATCH (p:Product)-[:HAS_BRAND]->(b:Brand) WHERE p.code IN $codes RETURN collect(DISTINCT b.key) AS c", P)
P["bk"] = brand_keys

PRODUCT_DROP = {"image", "our_score_parts"}
RECALL_DROP = {"image"}


def node_group(label, key, q, drop=()):
    data = [{k: v for k, v in r["n"].items() if k not in drop and v is not None} for r in rows(q, P)]
    props = [key] + sorted({k for d in data for k in d} - {key})
    return {"label": label, "key": key, "props": props,
            "rows": [[d.get(k) for k in props] for d in sorted(data, key=lambda d: str(d.get(key)))]}


nodes = [
    node_group("Plant", "code", "MATCH (n:Plant) WHERE n.code IN $pc RETURN properties(n) AS n"),
    node_group("Product", "code", "MATCH (n:Product) WHERE n.code IN $codes RETURN properties(n) AS n", PRODUCT_DROP),
    node_group("Recall", "id", "MATCH (n:Recall) WHERE n.id IN $rids RETURN properties(n) AS n", RECALL_DROP),
    node_group("Brand", "key", "MATCH (n:Brand) WHERE n.key IN $bk RETURN properties(n) AS n"),
    node_group("BrandFamily", "key", """MATCH (b:Brand)-[:IN_FAMILY]->(n:BrandFamily) WHERE b.key IN $bk
RETURN DISTINCT properties(n) AS n"""),
    node_group("Country", "code", """MATCH (p:Product)-[:SOLD_IN]->(n:Country) WHERE p.code IN $codes
RETURN DISTINCT properties(n) AS n"""),
    node_group("Additive", "code", "MATCH (n:Additive) RETURN properties(n) AS n"),
    node_group("Source", "id", "MATCH (n:Source) RETURN properties(n) AS n"),
]


def rel_group(typ, frm, fkey, to, tkey, q, props=()):
    data = rows(q, P)
    out_rows = sorted([[r["a"], r["b"]] + ([{k: v for k, v in r["p"].items() if v is not None}] if props else [])
                       for r in data], key=lambda x: (str(x[0]), str(x[1])))
    g = {"type": typ, "from": [frm, fkey], "to": [to, tkey], "rows": out_rows}
    if props:
        g["props"] = True
    return g


rels = [
    rel_group("MADE_AT", "Product", "code", "Plant", "code", """
MATCH (p:Product)-[:MADE_AT]->(pl:Plant) WHERE p.code IN $codes AND pl.code IN $pc RETURN p.code AS a, pl.code AS b"""),
    rel_group("HAS_BRAND", "Product", "code", "Brand", "key", """
MATCH (p:Product)-[:HAS_BRAND]->(b:Brand) WHERE p.code IN $codes RETURN p.code AS a, b.key AS b"""),
    rel_group("IN_FAMILY", "Brand", "key", "BrandFamily", "key", """
MATCH (b:Brand)-[:IN_FAMILY]->(f:BrandFamily) WHERE b.key IN $bk RETURN b.key AS a, f.key AS b"""),
    rel_group("SOLD_IN", "Product", "code", "Country", "code", """
MATCH (p:Product)-[:SOLD_IN]->(c:Country) WHERE p.code IN $codes RETURN p.code AS a, c.code AS b"""),
    rel_group("RECALLS", "Recall", "id", "Product", "code", """
MATCH (r:Recall)-[:RECALLS]->(p:Product) WHERE r.id IN $rids AND p.code IN $codes RETURN r.id AS a, p.code AS b"""),
    rel_group("AT_PLANT", "Recall", "id", "Plant", "code", """
MATCH (r:Recall)-[:AT_PLANT]->(pl:Plant) WHERE r.id IN $rids AND pl.code IN $pc RETURN r.id AS a, pl.code AS b"""),
    rel_group("CONTAINS", "Product", "code", "Additive", "code", """
MATCH (p:Product)-[:CONTAINS]->(a:Additive) WHERE p.code IN $codes RETURN p.code AS a, a.code AS b"""),
    rel_group("EVIDENCE", "Additive", "code", "Source", "id", """
MATCH (a:Additive)-[e:EVIDENCE]->(s:Source) RETURN a.code AS a, s.id AS b, properties(e) AS p""", props=True),
]

full = rows("MATCH (n) RETURN count(n) AS n")[0]["n"]
doc = {
    "format": "whopakit-wasm-subset/1",
    "built": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
    "source": os.path.basename(src),
    "full_store_nodes": full,
    "full_store_mb": round(os.path.getsize(src) / 1e6),
    "selection": {"home_recall_plants": sorted(home_recall_plants), "top_plants_by_families": top_plants,
                  "demo_plant": DEMO_PLANT},
    "credits": ["Open Food Facts (ODbL): products, plant codes, scores, allergens, additives",
                "RappelConso (Licence Ouverte 2.0): recall notices",
                "National lists of approved establishments: plant names (French Ministry of Agriculture, DGAL; other EU lists)"],
    "counts": {"nodes": {g["label"]: len(g["rows"]) for g in nodes}, "rels": {g["type"]: len(g["rows"]) for g in rels}},
    "nodes": nodes,
    "rels": rels,
}
os.makedirs(os.path.dirname(out), exist_ok=True)
raw = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
for ch in ("\u2014", "\u2013"):
    assert ch.encode("utf-8") not in raw, "dash left in the export"
tmp = out + ".tmp"
with open(tmp, "wb") as f:
    f.write(gzip.compress(raw, compresslevel=9, mtime=0))
os.replace(tmp, out)
n_nodes = sum(doc["counts"]["nodes"].values())
n_rels = sum(doc["counts"]["rels"].values())
print(f"{out}: {n_nodes} nodes, {n_rels} relationships, json {len(raw) / 1e6:.2f} MB, "
      f"gzip {os.path.getsize(out) / 1e6:.2f} MB, {time.time() - t0:.1f} s")
print(json.dumps(doc["counts"]))
