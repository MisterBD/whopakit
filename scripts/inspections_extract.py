"""Our French approved plants and their recalls (same two paths as /api/plant), from a copy of the store.
Usage: python -P extract.py <store.rl> <out.json>"""
import relate, json, sys
db = relate.connect(sys.argv[1])
def q(c, p=None): return [{k: r[k] for k in r.keys()} for r in db.execute(c, p or {})]
plants = q("""MATCH (pl:Plant {kind:'approved'}) WHERE pl.country = 'FR'
RETURN pl.code AS code, pl.n_products AS products, pl.n_brands AS brands, pl.n_families AS families,
       pl.n_countries AS countries, pl.n_recalls AS recalls""")
r1 = q("""MATCH (r:Recall)-[:AT_PLANT]->(pl:Plant {kind:'approved'}) WHERE pl.country = 'FR'
RETURN pl.code AS code, r.id AS id, r.date AS date, r.link AS link""")
r2 = q("""MATCH (r:Recall)-[:RECALLS]->(:Product)-[:MADE_AT]->(pl:Plant {kind:'approved'}) WHERE pl.country = 'FR'
RETURN DISTINCT pl.code AS code, r.id AS id, r.date AS date, r.link AS link""")
def iso(v): return v.isoformat() if hasattr(v, 'isoformat') else v
recs = {}
for r in r1 + r2:
    recs.setdefault(r['code'], {})[r['id']] = {'date': iso(r['date']), 'link': r['link']}
json.dump({'plants': plants, 'recalls': recs}, open(sys.argv[2], 'w'), default=str)
print(len(plants), 'plants', sum(len(v) for v in recs.values()), 'plant-recall pairs', len(recs), 'plants with a recall')
