"""Cut a small, self-contained Relate file around one plant (default: the Morbier demo case).

Usage: python scripts/make_example.py [full_store] [out_store] [plant_code]
Defaults: store/sameplant.rl -> examples/morbier.rl, plant FR-25-155-001.
The example holds the plant, every product made there, their brands, brand families and countries,
every recall linked to the plant or to one of those products (with the other plants those recalls name),
and, when the full store has the additives layer, the additives of those products and their sources.
From store v9 (recalls from across Europe): the country that issued each of those recalls (ISSUED_IN), the brand
families of the example they name (NAMES_BRAND) and the products of the example they likely show (LIKELY_PRODUCT).
The same indexes as the full store are created, so every API route works on the example.
"""
import os, sys
os.environ.setdefault("RELATE_TELEMETRY", "0")
import relate

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "store", "sameplant.rl")
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "examples", "morbier.rl")
plant = sys.argv[3] if len(sys.argv) > 3 else "FR-25-155-001"
if os.path.exists(out):
    sys.exit(f"{out} already exists: remove it first")

S = relate.connect(src, read_only=True)
rows = lambda q, p=None: [{k: r[k] for k in r.keys()} for r in S.execute(q, p or {})]
P = {"plant": plant}
products = rows("MATCH (p:Product)-[:MADE_AT]->(:Plant {code: $plant}) RETURN DISTINCT properties(p) AS n", P)
codes = [x["n"]["code"] for x in products]
recalls = rows("""MATCH (r:Recall) WHERE EXISTS { MATCH (r)-[:AT_PLANT]->(:Plant {code: $plant}) }
   OR EXISTS { MATCH (r)-[:RECALLS]->(p:Product) WHERE p.code IN $codes }
RETURN DISTINCT properties(r) AS n""", {"plant": plant, "codes": codes})
rids = [x["n"]["id"] for x in recalls]
plants = rows("""MATCH (pl:Plant) WHERE pl.code = $plant OR EXISTS { MATCH (r:Recall)-[:AT_PLANT]->(pl) WHERE r.id IN $rids }
RETURN DISTINCT properties(pl) AS n""", {"plant": plant, "rids": rids})
pcodes = [x["n"]["code"] for x in plants]
brands = rows("MATCH (p:Product)-[:HAS_BRAND]->(b:Brand) WHERE p.code IN $codes RETURN DISTINCT properties(b) AS n", {"codes": codes})
bkeys = [x["n"]["key"] for x in brands]
fams = rows("MATCH (b:Brand)-[:IN_FAMILY]->(f:BrandFamily) WHERE b.key IN $k RETURN DISTINCT properties(f) AS n", {"k": bkeys})
countries = rows("""MATCH (c:Country) WHERE EXISTS { MATCH (p:Product)-[:SOLD_IN]->(c) WHERE p.code IN $codes }
   OR EXISTS { MATCH (r:Recall)-[:ISSUED_IN]->(c) WHERE r.id IN $rids }
RETURN DISTINCT properties(c) AS n""", {"codes": codes, "rids": rids})
fkeys = [x["n"]["key"] for x in fams]
rel = lambda q, p: rows(q, p)
made = rel("MATCH (p:Product)-[:MADE_AT]->(pl:Plant) WHERE p.code IN $codes AND pl.code IN $pc RETURN p.code AS a, pl.code AS b", {"codes": codes, "pc": pcodes})
hasb = rel("MATCH (p:Product)-[:HAS_BRAND]->(b:Brand) WHERE p.code IN $codes RETURN p.code AS a, b.key AS b", {"codes": codes})
infam = rel("MATCH (b:Brand)-[:IN_FAMILY]->(f:BrandFamily) WHERE b.key IN $k RETURN b.key AS a, f.key AS b", {"k": bkeys})
sold = rel("MATCH (p:Product)-[:SOLD_IN]->(c:Country) WHERE p.code IN $codes RETURN p.code AS a, c.code AS b", {"codes": codes})
rec = rel("MATCH (r:Recall)-[:RECALLS]->(p:Product) WHERE r.id IN $rids AND p.code IN $codes RETURN r.id AS a, p.code AS b", {"rids": rids, "codes": codes})
atp = rel("MATCH (r:Recall)-[:AT_PLANT]->(pl:Plant) WHERE r.id IN $rids AND pl.code IN $pc RETURN r.id AS a, pl.code AS b", {"rids": rids, "pc": pcodes})
issued = rel("MATCH (r:Recall)-[:ISSUED_IN]->(c:Country) WHERE r.id IN $rids RETURN r.id AS a, c.code AS b", {"rids": rids})
names = rel("""MATCH (r:Recall)-[e:NAMES_BRAND]->(f:BrandFamily) WHERE r.id IN $rids AND f.key IN $fk
RETURN r.id AS a, f.key AS b, e.how AS how, e.score AS score""", {"rids": rids, "fk": fkeys})
likely = rel("""MATCH (r:Recall)-[e:LIKELY_PRODUCT]->(p:Product) WHERE r.id IN $rids AND p.code IN $codes
RETURN r.id AS a, p.code AS b, e.score AS score, e.method AS method""", {"rids": rids, "codes": codes})
# additives layer (store v6 and later): Additive and Source nodes, CONTAINS and EVIDENCE edges
labels = {x["l"] for x in rows("MATCH (n) RETURN DISTINCT labels(n)[0] AS l")}
adds = srcs = cont = evid = []
if "Additive" in labels:
    adds = rows("MATCH (p:Product)-[:CONTAINS]->(a:Additive) WHERE p.code IN $codes RETURN DISTINCT properties(a) AS n", {"codes": codes})
    acodes = [x["n"]["code"] for x in adds]
    srcs = rows("MATCH (a:Additive)-[:EVIDENCE]->(s:Source) WHERE a.code IN $ac RETURN DISTINCT properties(s) AS n", {"ac": acodes})
    cont = rel("MATCH (p:Product)-[:CONTAINS]->(a:Additive) WHERE p.code IN $codes RETURN p.code AS a, a.code AS b", {"codes": codes})
    evid = rel("""MATCH (a:Additive)-[e:EVIDENCE]->(s:Source) WHERE a.code IN $ac
RETURN a.code AS a, s.id AS b, e.role AS role, e.signal AS signal, e.via AS via""", {"ac": acodes})

os.makedirs(os.path.dirname(out), exist_ok=True)
D = relate.connect(out)
for q in ["CREATE CONSTRAINT product_code IF NOT EXISTS FOR (n:Product) REQUIRE n.code IS UNIQUE",
          "CREATE CONSTRAINT plant_code IF NOT EXISTS FOR (n:Plant) REQUIRE n.code IS UNIQUE",
          "CREATE CONSTRAINT brand_key IF NOT EXISTS FOR (n:Brand) REQUIRE n.key IS UNIQUE",
          "CREATE CONSTRAINT family_key IF NOT EXISTS FOR (n:BrandFamily) REQUIRE n.key IS UNIQUE",
          "CREATE CONSTRAINT country_code IF NOT EXISTS FOR (n:Country) REQUIRE n.code IS UNIQUE",
          "CREATE CONSTRAINT recall_id IF NOT EXISTS FOR (n:Recall) REQUIRE n.id IS UNIQUE",
          "CREATE CONSTRAINT additive_code IF NOT EXISTS FOR (n:Additive) REQUIRE n.code IS UNIQUE",
          "CREATE CONSTRAINT source_id IF NOT EXISTS FOR (n:Source) REQUIRE n.id IS UNIQUE"]:
    D.execute(q)
for label, key, data in [("Product", "code", products), ("Plant", "code", plants), ("Brand", "key", brands),
                         ("BrandFamily", "key", fams), ("Country", "code", countries), ("Recall", "id", recalls),
                         ("Additive", "code", adds), ("Source", "id", srcs)]:
    D.execute(f"UNWIND $rows AS r MERGE (n:{label} {{{key}: r.{key}}}) SET n += r", {"rows": [x["n"] for x in data]})
for q, data in [("MATCH (a:Product {code: r.a}) MATCH (b:Plant {code: r.b}) CREATE (a)-[:MADE_AT]->(b)", made),
                ("MATCH (a:Product {code: r.a}) MATCH (b:Brand {key: r.b}) CREATE (a)-[:HAS_BRAND]->(b)", hasb),
                ("MATCH (a:Brand {key: r.a}) MATCH (b:BrandFamily {key: r.b}) CREATE (a)-[:IN_FAMILY]->(b)", infam),
                ("MATCH (a:Product {code: r.a}) MATCH (b:Country {code: r.b}) CREATE (a)-[:SOLD_IN]->(b)", sold),
                ("MATCH (a:Recall {id: r.a}) MATCH (b:Product {code: r.b}) CREATE (a)-[:RECALLS]->(b)", rec),
                ("MATCH (a:Recall {id: r.a}) MATCH (b:Plant {code: r.b}) CREATE (a)-[:AT_PLANT]->(b)", atp),
                ("MATCH (a:Recall {id: r.a}) MATCH (b:Country {code: r.b}) CREATE (a)-[:ISSUED_IN]->(b)", issued),
                ("MATCH (a:Recall {id: r.a}) MATCH (b:BrandFamily {key: r.b}) "
                 "CREATE (a)-[:NAMES_BRAND {how: r.how, score: r.score}]->(b)", names),
                ("MATCH (a:Recall {id: r.a}) MATCH (b:Product {code: r.b}) "
                 "CREATE (a)-[:LIKELY_PRODUCT {score: r.score, method: r.method}]->(b)", likely),
                ("MATCH (a:Product {code: r.a}) MATCH (b:Additive {code: r.b}) CREATE (a)-[:CONTAINS]->(b)", cont),
                ("MATCH (a:Additive {code: r.a}) MATCH (b:Source {id: r.b}) "
                 "CREATE (a)-[:EVIDENCE {role: r.role, signal: r.signal, via: r.via}]->(b)", evid)]:
    if data:
        D.execute("UNWIND $rows AS r " + q, {"rows": data})
for q in ["CREATE INDEX plant_kind IF NOT EXISTS FOR (n:Plant) ON (n.kind)",
          "CREATE FULLTEXT INDEX product_text IF NOT EXISTS FOR (n:Product) ON EACH [n.name]",
          "CREATE FULLTEXT INDEX family_text IF NOT EXISTS FOR (n:BrandFamily) ON EACH [n.name]"]:
    try:
        D.execute(q)
    except Exception as e:
        print("index skipped:", q, e)
D.close()
print(f"{out}: {len(products)} products, {len(plants)} plants, {len(brands)} brands, {len(fams)} families, "
      f"{len(countries)} countries, {len(recalls)} recalls, {len(adds)} additives, {len(srcs)} sources")
