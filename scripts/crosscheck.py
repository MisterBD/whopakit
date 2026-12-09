"""Independent cross-check: recompute the sister-product totals of every recall from the raw files, in plain Python
(no Relate, no Cypher), and compare them with what the app's Cypher returns on a store.

Raw files (committed): data/extract/off-plants-extract-v2.tsv.gz (Open Food Facts: barcode -> plant codes) and
data/extract/rappelconso.json.gz (RappelConso: notice -> barcodes in its lot lines, printed health mark, date).
Only the health mark parser is shared with build.py (normalize_plant_code); the joins, the "sister" rule and the
before / later split are written again here, from the definitions in the README.

Usage: python scripts/crosscheck.py [store]      default: examples/morbier.rl (also works on store/sameplant.rl)
Compares every recall of the store that names a plant. Exit code 0 when all agree.
"""
import collections, csv, gzip, json, os, re, sys

os.environ.setdefault("RELATE_TELEMETRY", "0")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from build import normalize_plant_code  # noqa: E402
import relate  # noqa: E402

csv.field_size_limit(sys.maxsize)
store = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "examples", "morbier.rl")

# ---- 1. raw files, plain Python
made_at = collections.defaultdict(set)              # barcode -> plant codes
with gzip.open(os.path.join(ROOT, "data", "extract", "off-plants-extract-v2.tsv.gz"), "rt", encoding="utf-8", errors="replace") as f:
    for row in csv.DictReader(f, delimiter="\t"):
        code = (row.get("code") or "").strip()
        keys = [i.split("|", 1)[0] for i in (row.get("plant_keys") or "").split(",") if "|" in i]
        if code and keys:
            made_at[code].update(keys)
plants = set().union(*made_at.values())
plant_products = collections.defaultdict(set)
for code, ks in made_at.items():
    for k in ks:
        plant_products[k].add(code)
by_stripped = {c.lstrip("0"): c for c in made_at}

notices = json.load(gzip.open(os.path.join(ROOT, "data", "extract", "rappelconso.json.gz"), "rt", encoding="utf-8"))
latest = {}
for n in notices:                                   # a notice can be republished: its latest version counts
    k = n.get("numero_fiche") or n.get("id")
    if k not in latest or (n.get("numero_version") or 0) > (latest[k].get("numero_version") or 0):
        latest[k] = n
recall_date, recall_products, recall_plants = {}, collections.defaultdict(set), collections.defaultdict(set)
product_recalls = collections.defaultdict(set)
for n in latest.values():
    rid = str(n.get("id"))
    for ident in n.get("identification_produits") or []:
        g = re.sub(r"\D", "", str(ident).split("$")[0])
        if len(g) >= 8 and g.lstrip("0") in by_stripped:
            recall_products[rid].add(by_stripped[g.lstrip("0")])
    for k, _, _ in normalize_plant_code(n.get("marque_salubrite") or ""):
        if k in plants:
            recall_plants[rid].add(k)
    if recall_products[rid] or recall_plants[rid]:
        recall_date[rid] = (n.get("date_publication") or "")[:10]
        for c in recall_products[rid]:
            product_recalls[c].add(rid)


def oracle(rid):
    """Sister products of a recall: made at a plant the notice names, not recalled by this notice itself.
    before = has another notice of its own dated on or before this one; later = only after it."""
    sisters = set().union(*(plant_products[k] for k in recall_plants[rid])) - recall_products[rid]
    before = later = 0
    for o in sisters:
        own = [recall_date[x] for x in product_recalls[o] if x != rid]
        if any(d <= recall_date[rid] for d in own):
            before += 1
        elif own:
            later += 1
    return {"total": len(sisters), "with_own": before + later, "before": before, "later": later}


# ---- 2. the same totals with the app's Cypher (app.py, /api/recall/{id}, no filter)
TOTALS = """
MATCH (r:Recall {id: $id})-[:AT_PLANT]->(:Plant)<-[:MADE_AT]-(other:Product)
WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(other) }
WITH DISTINCT r, other
OPTIONAL MATCH (other)<-[:RECALLS]-(r2:Recall)
WHERE r2.id <> r.id
WITH r, other, collect(r2.date) AS ds
RETURN count(other) AS total,
       sum(CASE WHEN size(ds) > 0 THEN 1 ELSE 0 END) AS with_own,
       sum(CASE WHEN any(x IN ds WHERE x <= r.date) THEN 1 ELSE 0 END) AS before,
       sum(CASE WHEN size(ds) > 0 AND all(x IN ds WHERE x > r.date) THEN 1 ELSE 0 END) AS later"""
db = relate.connect(store, read_only=True)
rows = lambda q, p=None: [{k: r[k] for k in r.keys()} for r in db.execute(q, p or {})]
ids = [r["id"] for r in rows("MATCH (r:Recall) WHERE EXISTS { MATCH (r)-[:AT_PLANT]->(:Plant) } RETURN r.id AS id ORDER BY id")]
# a cut-out store (the example) holds every product of some plants only: compare the recalls whose plants are complete
in_store = {r["code"]: r["n"] for r in rows("MATCH (pl:Plant) OPTIONAL MATCH (pl)<-[:MADE_AT]-(p:Product) RETURN pl.code AS code, count(p) AS n")}
complete = {k for k, n in in_store.items() if n == len(plant_products[k])}
agree, diff, skipped, sisters = 0, [], 0, 0
for rid in ids:
    if not recall_plants[rid] <= complete:
        skipped += 1
        continue
    got = rows(TOTALS, {"id": rid})[0]
    exp = oracle(rid)
    sisters += exp["total"]
    if all(got[k] == v for k, v in exp.items()):
        agree += 1
    else:
        diff.append((rid, exp, {k: got[k] for k in exp}))
db.close()
print(f"{store}: {agree} of {agree + len(diff)} recalls that name a plant agree with the plain-Python recount "
      f"({sisters:,} sister products compared)" + (f", {skipped} skipped (plants not complete in this store)" if skipped else ""))
for rid, exp, got in diff[:10]:
    print(f"  recall {rid}: python {exp} != cypher {got}")
sys.exit(0 if not diff and agree else 1)
