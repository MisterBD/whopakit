"""Export what the Europe map needs from a read-only copy of the store. Usage: export_store.py STORE.rl OUT_DIR"""
import json, os, sys

os.environ.setdefault("RELATE_TELEMETRY", "0")
import relate

store, out = sys.argv[1], sys.argv[2]
db = relate.connect(store, read_only=True)


def q(c):
    return [{k: r[k] for k in r.keys()} for r in db.execute(c, {})]


data = {
    "plants": q("""MATCH (pl:Plant)
RETURN pl.code AS code, pl.country AS country, pl.kind AS kind, pl.name AS name, pl.town AS town,
       pl.n_products AS n_products, pl.n_brands AS n_brands, pl.n_families AS n_families, pl.n_countries AS n_countries,
       pl.n_recalls AS n_recalls"""),
    "fams": q("""MATCH (pl:Plant)<-[:MADE_AT]-(p:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
RETURN pl.code AS code, f.name AS fam, count(DISTINCT p) AS n"""),
    # a lifted recall (store v11e) is no recall of the plant: out of the map's counts, like pl.n_recalls
    "recalls": q("""MATCH (r:Recall)-[:AT_PLANT]->(pl:Plant) WHERE coalesce(r.status, '') <> 'lifted'
RETURN DISTINCT r.id AS rid, r.country AS rc, pl.code AS code
UNION
MATCH (r:Recall)-[:RECALLS]->(:Product)-[:MADE_AT]->(pl:Plant) WHERE coalesce(r.status, '') <> 'lifted'
RETURN DISTINCT r.id AS rid, r.country AS rc, pl.code AS code"""),
}
os.makedirs(out, exist_ok=True)
for k, v in data.items():
    json.dump({"rows": v}, open(os.path.join(out, k + ".json"), "w"), ensure_ascii=False)
    print(k, len(v))
