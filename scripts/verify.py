"""Check three results of the Morbier demo case against a Relate file, with the Cypher behind each.

Usage: python scripts/verify.py [store]      (default: examples/morbier.rl, also works on store/sameplant.rl)
Exit code 0 when all checks pass.
"""
import os, sys
os.environ.setdefault("RELATE_TELEMETRY", "0")
import relate

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
store = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "examples", "morbier.rl")
db = relate.connect(store, read_only=True)
one = lambda q, p: [{k: r[k] for k in r.keys()} for r in db.execute(q, p)][0]

CHECKS = [
    ("Recall 17265 (Morbier, 29 Jan 2025) names plant FR-25-155-001 by its health mark",
     "MATCH (r:Recall {id: $id})-[:AT_PLANT]->(pl:Plant) RETURN collect(pl.code) AS plants",
     {"id": "17265"}, {"plants": ["FR-25-155-001"]}),
    ("The same plant makes 142 other products in Open Food Facts (its sister products)",
     """MATCH (r:Recall {id: $id})-[:AT_PLANT]->(:Plant)<-[:MADE_AT]-(o:Product)
WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(o) }
RETURN count(DISTINCT o) AS sister_products""",
     {"id": "17265"}, {"sister_products": 142}),
    ("15 sister products have a recall of their own: 7 on or before 29 Jan 2025, 8 only after it",
     """MATCH (r:Recall {id: $id})-[:AT_PLANT]->(:Plant)<-[:MADE_AT]-(o:Product)
WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(o) }
WITH DISTINCT r, o
MATCH (o)<-[:RECALLS]-(r2:Recall) WHERE r2.id <> r.id
WITH r, o, collect(r2.date) AS ds
RETURN count(o) AS with_own_recall,
       sum(CASE WHEN any(d IN ds WHERE d <= r.date) THEN 1 ELSE 0 END) AS before,
       sum(CASE WHEN all(d IN ds WHERE d > r.date) THEN 1 ELSE 0 END) AS after""",
     {"id": "17265"}, {"with_own_recall": 15, "before": 7, "after": 8}),
]
ok = True
for title, cypher, params, expected in CHECKS:
    got = one(cypher, params)
    passed = all(got.get(k) == v for k, v in expected.items())
    ok &= passed
    print(("PASS " if passed else "FAIL ") + title)
    print("     " + cypher.replace("\n", "\n     "))
    print(f"     expected {expected}, got { {k: got.get(k) for k in expected} }\n")
print("All checks passed." if ok else "Some checks failed.")
sys.exit(0 if ok else 1)
