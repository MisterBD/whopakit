"""Ingredient layer of the Whopakit build (v10).

    (:Ingredient {id, name, name_fr, allergen, e_number, n_products, n_recalls, n_alerts})  id = Open Food Facts taxonomy id
    (:Ingredient)-[:IS_A {source}]->(:Ingredient)         taxonomy parent (en:tahini IS_A en:sesame-paste IS_A en:sesame);
                                                          source 'off', or 'whopakit' for the one curated edge
                                                          (en:carob-seed-flour IS_A en:e410: OFF's two ids for locust bean gum)
    (:Product)-[:HAS_INGREDIENT {rank}]->(:Ingredient)    declared ingredient, rank = order in OFF's parsed list
    (:Recall)-[:CONCERNS_INGREDIENT {how, confidence, agent}]->(:Ingredient)   the notice names this ingredient
    (:Alert)-[:CONCERNS_INGREDIENT {how, confidence, agent}]->(:Ingredient)    same, for an ingredient alert
    (:Alert)-[:ISSUED_IN]->(:Country)                     country of the authority (when that Country node exists)
    (:Ingredient)-[:IS_ADDITIVE]->(:Additive)             E-number ingredients to the existing Additive nodes

(:Alert) nodes: official notices that name an ingredient in their text and link to nothing else in the graph (no
barcode, no health mark, no brand of the graph; mostly RASFF notifications such as "ethylene oxide in sesame seeds
from India"). An alert is NOT a recall of a product of the graph: it says an ingredient was found unsafe somewhere.
Same properties as a Recall node, link = 'ingredient'.

Called by build.py main() when SP_LAYERS holds "ingredients" (see build.py). Same code and data as the layer measured
on 9 December 2026, with these settings:
- SP_INGREDIENT_CUT: proposed (default, has_ingredient.tsv.gz, ~244 k edges), lean (has_ingredient_lean.tsv.gz,
  ~135 k: without the milk and gluten classes, already on the product as p.allergens) or full;
- strict by default (v10): only the links read in the notice text (how = reason_names, title_is_ingredient,
  undeclared_allergen); the inferred ones (recalled_product_suspect, title_names_suspect, crisis_*) are left out.
  SP_INGREDIENT_STRICT=0 keeps them;
- SP_INGREDIENT_MIN_CONF (default 0.6): minimum confidence of a CONCERNS_INGREDIENT edge;
- SP_INGREDIENT_ALERTS (default 1): ingredient alerts enter the graph as (:Alert) nodes; threshold
  SP_ALERT_MIN_CONF (default 0.8, read in the text).
"""
import collections, csv, gzip, hashlib, json, os, time

# the extracts are not in this repository (the release file already holds the layer): SP_INGREDIENTS names their folder
FOLDER = os.environ.get("SP_INGREDIENTS") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "raw", "ingredients")
CUTS = {"proposed": "has_ingredient.tsv.gz", "lean": "has_ingredient_lean.tsv.gz", "full": "has_ingredient_full.tsv.gz"}
CUT_NAME = (os.environ.get("SP_INGREDIENT_CUT") or "proposed").strip()
CUT = CUTS.get(CUT_NAME, CUT_NAME)
MIN_CONF = float(os.environ.get("SP_INGREDIENT_MIN_CONF") or 0.6)
ALERT_MIN_CONF = float(os.environ.get("SP_ALERT_MIN_CONF") or 0.8)
STRICT = os.environ.get("SP_INGREDIENT_STRICT", "1") != "0"
ALERTS = os.environ.get("SP_INGREDIENT_ALERTS", "1") != "0"
# edges inferred rather than read in the notice text (precision measured apart): left out when strict
INFERRED = {"recalled_product_suspect", "title_names_suspect", "crisis_stabiliser", "crisis_icecream"}
BATCH = 5000

CYPHER = {
    "constraint": "CREATE CONSTRAINT ingredient_id IF NOT EXISTS FOR (n:Ingredient) REQUIRE n.id IS UNIQUE",
    "nodes": "UNWIND $rows AS r MERGE (n:Ingredient {id: r.id}) SET n.name = r.name, n.name_fr = r.name_fr, "
             "n.allergen = r.allergen, n.e_number = r.e_number, n.n_products = r.n_products, n.n_recalls = r.n_recalls, "
             "n.n_alerts = r.n_alerts",
    "is_a": "UNWIND $rows AS r MATCH (a:Ingredient {id: r.a}) MATCH (b:Ingredient {id: r.b}) "
            "CREATE (a)-[:IS_A {source: r.source}]->(b)",
    "has": "UNWIND $rows AS r MATCH (a:Product {code: r.a}) MATCH (b:Ingredient {id: r.b}) "
           "CREATE (a)-[:HAS_INGREDIENT {rank: r.rank}]->(b)",
    "concerns": "UNWIND $rows AS r MATCH (a:Recall {id: r.a}) MATCH (b:Ingredient {id: r.b}) "
                "CREATE (a)-[:CONCERNS_INGREDIENT {how: r.how, confidence: r.confidence, agent: r.agent}]->(b)",
    "alert_concerns": "UNWIND $rows AS r MATCH (a:Alert {id: r.a}) MATCH (b:Ingredient {id: r.b}) "
                      "CREATE (a)-[:CONCERNS_INGREDIENT {how: r.how, confidence: r.confidence, agent: r.agent}]->(b)",
    "additive": "UNWIND $rows AS r MATCH (a:Ingredient {id: r.a}) MATCH (b:Additive {code: r.b}) "
                "CREATE (a)-[:IS_ADDITIVE]->(b)",
}


def _sha(name):
    with open(os.path.join(FOLDER, name), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:16]


def alert_candidates(threshold=None):
    """Notice ids that name an ingredient in their text (confidence >= threshold, never an inferred link): the notices
    that become (:Alert) nodes when they link to nothing else (build.load_recalls decides, it knows the other links)."""
    threshold = ALERT_MIN_CONF if threshold is None else threshold
    out = set()
    if not ALERTS:
        return out
    for line in open(os.path.join(FOLDER, "recall_ingredient.jsonl"), encoding="utf-8"):
        d = json.loads(line)
        if d["confidence"] >= threshold and d["how"] not in INFERRED:
            out.add(d["recall"])
    return out


def read_rows(recall_ids, product_codes, additive_codes=(), alert_ids=(), cut=CUT, min_conf=MIN_CONF, strict=STRICT,
              not_counted=()):
    """Plain-Python rows for the Cypher above, filtered to the nodes that exist in this build. not_counted: recalls
    that keep their links but count in no n_recalls (lifted recalls, store v11e)."""
    nodes = {}
    for line in open(os.path.join(FOLDER, "ingredients.jsonl"), encoding="utf-8"):
        d = json.loads(line)
        nodes[d["id"]] = {"id": d["id"], "name": d["name"], "name_fr": d["name_fr"], "allergen": d["allergen"],
                          "e_number": d["e_number"], "n_products": 0, "n_recalls": 0, "n_alerts": 0}
    is_a = []
    with open(os.path.join(FOLDER, "is_a.tsv"), encoding="utf-8") as f:
        next(f)
        for line in f:
            a, b, src = line.rstrip("\n").split("\t")
            if a in nodes and b in nodes:
                is_a.append({"a": a, "b": b, "source": src})
    has = []
    with gzip.open(os.path.join(FOLDER, cut), "rt", encoding="utf-8") as f:
        next(f)
        for line in f:
            c, t, r = line.rstrip("\n").split("\t")
            if c in product_codes and t in nodes:
                has.append({"a": c, "b": t, "rank": int(r)})
                nodes[t]["n_products"] += 1
    concerns, alert_concerns, seen = [], [], set()
    for line in open(os.path.join(FOLDER, "recall_ingredient.jsonl"), encoding="utf-8"):
        d = json.loads(line)
        rid = d["recall"]
        if d["confidence"] < min_conf or d["ingredient"] not in nodes:
            continue
        if rid not in recall_ids and rid not in alert_ids:
            continue
        if strict and d["how"] in INFERRED:
            continue
        k = (rid, d["ingredient"])
        if k in seen:
            continue
        seen.add(k)
        row = {"a": rid, "b": d["ingredient"], "how": d["how"], "confidence": d["confidence"], "agent": d.get("agent", "")}
        if rid in recall_ids:
            concerns.append(row)
            if rid not in not_counted:
                nodes[d["ingredient"]]["n_recalls"] += 1
        else:
            alert_concerns.append(row)
            nodes[d["ingredient"]]["n_alerts"] += 1
    additive = [{"a": n["id"], "b": n["e_number"]} for n in nodes.values()
                if n["e_number"] and n["e_number"] in set(additive_codes)]
    return {"nodes": list(nodes.values()), "is_a": is_a, "has": has, "concerns": concerns,
            "alert_concerns": alert_concerns, "additive": additive}


def load_ingredients(db, recall_ids, product_codes, additive_codes=(), alert_ids=(), **kw):
    """Write the layer into an open relate connection (after the Alert nodes, when there are any). Returns counts."""
    t0 = time.time()
    rows = read_rows(set(recall_ids), set(product_codes), set(additive_codes), set(alert_ids), **kw)
    db.execute(CYPHER["constraint"])
    stats = {"cut": CUT_NAME if CUT_NAME in CUTS else CUT, "cut_file": os.path.basename(kw.get("cut", CUT)),
             "strict": kw.get("strict", STRICT), "min_conf": kw.get("min_conf", MIN_CONF)}
    for key in ("nodes", "is_a", "has", "concerns", "alert_concerns", "additive"):
        t = time.time()
        data = rows[key]
        for i in range(0, len(data), BATCH):
            db.execute(CYPHER[key], {"rows": data[i:i + BATCH]})
        stats[key] = len(data)
        print(f"  ingredients {key}: {len(data)} in {time.time()-t:.1f}s")
    stats["by_how"] = dict(collections.Counter(r["how"] for r in rows["concerns"]))
    stats["by_agent"] = dict(collections.Counter(r["agent"] for r in rows["concerns"]).most_common(12))
    stats["alerts_by_how"] = dict(collections.Counter(r["how"] for r in rows["alert_concerns"]))
    stats["alerts_by_agent"] = dict(collections.Counter(r["agent"] for r in rows["alert_concerns"]).most_common(12))
    stats["products_with_ingredients_edges"] = len({r["a"] for r in rows["has"]})
    stats["ingredients_named"] = sum(1 for n in rows["nodes"] if n["n_recalls"] or n["n_alerts"])
    stats["data"] = {f: _sha(f) for f in ("ingredients.jsonl", "is_a.tsv", os.path.basename(kw.get("cut", CUT)),
                                          "recall_ingredient.jsonl")}
    stats["data_folder"] = os.path.basename(os.path.normpath(FOLDER))  # no host path in the published meta
    stats["seconds"] = round(time.time() - t0, 1)
    return stats
