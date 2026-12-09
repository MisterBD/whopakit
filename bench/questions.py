"""25 benchmark questions, each with ONE checkable answer computed from the Whopakit Relate graph.

Each question carries the Cypher that produces its ground truth (column `answer`), so anyone can recompute it:
  python3 questions.py --live      recompute every answer on the public read-only Relate MCP (/mcp, read_cypher)
  .venv/bin/python questions.py --local PATH.rl   recompute on a local copy of the store (relate-db installed)
Both write nothing unless --write is given; --write saves ground_truth.json (used by run.py and grade.py).
`expected` is the value recorded when the set was frozen (2026-12-09, store build v7): recomputing checks for drift.

Wording rules: plain English, only identifiers a user can hold (barcode on the pack, recall notice number, health mark
printed on the pack). Answer types drive both the format asked of the model and the grading (see grade.py).
"""
import json
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = "https://mcp.whopakit.org"

# Sister products of a recall, exactly as the app defines them: products MADE_AT a plant the notice names (AT_PLANT),
# minus the product(s) the notice itself recalls.
_SIS = ("MATCH (r:Recall {id: $rid})-[:AT_PLANT]->(:Plant)<-[:MADE_AT]-(o:Product) "
        "WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(o) } ")

QUESTIONS = [
    # ---------------------------------------------------------------- shopper: a barcode in hand
    {"id": "Q01", "persona": "shopper", "kind": "barcode recall status (recalled)", "type": "yesno",
     "question": "I have a Morbier cheese with barcode 3760074963249. Has this exact product (this barcode) been the "
                 "subject of an official French product recall notice (RappelConso)?",
     "cypher": "MATCH (p:Product {code: '3760074963249'}) RETURN EXISTS { MATCH (:Recall)-[:RECALLS]->(p) } AS answer LIMIT 1",
     "expected": "yes"},
    {"id": "Q02", "persona": "shopper", "kind": "recall notices of a barcode", "type": "list_id",
     "question": "Which RappelConso recall notice numbers cover the Morbier cheese with barcode 3760074963249? "
                 "List every notice number.",
     "cypher": "MATCH (r:Recall)-[:RECALLS]->(:Product {code: '3760074963249'}) RETURN DISTINCT r.id AS answer LIMIT 100",
     "expected": ["17473", "17495"]},
    {"id": "Q03", "persona": "shopper", "kind": "barcode recall status (clean)", "type": "yesno",
     "question": "Is there an official French recall notice (RappelConso) for Lidl's cheese 'Mont du Massif Jurassien', "
                 "barcode 4056489515876?",
     "cypher": "MATCH (p:Product {code: '4056489515876'}) RETURN EXISTS { MATCH (:Recall)-[:RECALLS]->(p) } AS answer LIMIT 1",
     "expected": "no"},
    {"id": "Q04", "persona": "shopper", "kind": "barcode recall status (clean)", "type": "yesno",
     "question": "Has E.Leclerc's Eco+ crème fraîche épaisse 15% (barcode 3450970060455) ever been the subject of an "
                 "official French recall notice (RappelConso)?",
     "cypher": "MATCH (p:Product {code: '3450970060455'}) RETURN EXISTS { MATCH (:Recall)-[:RECALLS]->(p) } AS answer LIMIT 1",
     "expected": "no"},
    {"id": "Q05", "persona": "shopper", "kind": "Nutri-Score of a product", "type": "nutriscore",
     "question": "What is the Nutri-Score of the Morbier cheese with barcode 3760074963249?",
     "cypher": "MATCH (p:Product {code: '3760074963249'}) RETURN p.nutriscore AS answer LIMIT 1",
     "expected": "d"},
    {"id": "Q06", "persona": "shopper", "kind": "NOVA group of a product", "type": "nova",
     "question": "What NOVA group (1 to 4) is Yoplait Skyr nature 0%, barcode 3329770077003?",
     "cypher": "MATCH (p:Product {code: '3329770077003'}) RETURN p.nova AS answer LIMIT 1",
     "expected": 1},
    {"id": "Q07", "persona": "shopper", "kind": "additives rated high risk in a product", "type": "list_additive",
     "question": "Which additives in Panzani 'Le Ravioli Carbonara' (barcode 3261052884407) are rated high risk "
                 "(the highest health-concern tier)? Give their E-numbers.",
     "cypher": "MATCH (:Product {code: '3261052884407'})-[:CONTAINS]->(a:Additive {risk: 'high'}) "
               "RETURN DISTINCT a.code AS answer LIMIT 100",
     "expected": ["E171", "E250"]},
    {"id": "Q08", "persona": "shopper", "kind": "plant behind a barcode (code)", "type": "plant_code",
     "question": "Which plant made the Morbier cheese with barcode 3760074963249? Give the plant's EU health-mark "
                 "(oval stamp) code.",
     "cypher": "MATCH (:Product {code: '3760074963249'})-[:MADE_AT]->(pl:Plant) RETURN pl.code AS answer LIMIT 10",
     "expected": "FR-25-155-001"},
    {"id": "Q09", "persona": "journalist", "kind": "company behind a store brand", "type": "name",
     "question": "Lidl's cheese 'Mont du Massif Jurassien' (barcode 4056489515876) is a store brand. Which company's "
                 "plant actually makes it? Give the company name.",
     "cypher": "MATCH (:Product {code: '4056489515876'})-[:MADE_AT]->(pl:Plant) RETURN pl.name AS answer LIMIT 10",
     "expected": "SA PERRIN VERMOT",
     # 'Fromagerie Jean Perrin' is the trade name of SA Perrin Vermot at Cleron: accepted as the same company.
     "accept": ["perrin vermot", "jean perrin"]},
    {"id": "Q10", "persona": "journalist", "kind": "company behind a store brand", "type": "name",
     "question": "E.Leclerc's Eco+ crème fraîche épaisse 15% (barcode 3450970060455) is a store brand. Which company's "
                 "plant actually makes it? Give the company name.",
     "cypher": "MATCH (:Product {code: '3450970060455'})-[:MADE_AT]->(pl:Plant) RETURN pl.name AS answer LIMIT 10",
     "expected": "YOPLAIT PRODUCTION FRANCE",
     "accept": ["yoplait"]},
    {"id": "Q11", "persona": "shopper", "kind": "town of the plant behind a barcode", "type": "name",
     "question": "In which town is the plant that makes REWE ja! Hähnchen Schnitzel (barcode 4337256240260)?",
     "cypher": "MATCH (:Product {code: '4337256240260'})-[:MADE_AT]->(pl:Plant) RETURN pl.town AS answer LIMIT 10",
     "expected": "Rheda-Wiedenbrück",
     "accept": ["rheda wiedenbruck"]},
    {"id": "Q12", "persona": "shopper", "kind": "same plant, two barcodes", "type": "yesno",
     "question": "Do the Morbier cheese with barcode 3760074963249 and Lidl's 'Mont du Massif Jurassien' with barcode "
                 "4056489515876 come out of the same plant?",
     "cypher": "MATCH (a:Product {code: '3760074963249'}), (b:Product {code: '4056489515876'}) "
               "RETURN EXISTS { MATCH (a)-[:MADE_AT]->(:Plant)<-[:MADE_AT]-(b) } AS answer LIMIT 1",
     "expected": "yes"},
    # ---------------------------------------------------------------- quality team: a recall notice in hand
    {"id": "Q13", "persona": "quality team", "kind": "date of a recall", "type": "date",
     "question": "On what date was RappelConso recall notice 17265 (Petit Prix Morbier AOP raw milk 180 g) published?",
     "cypher": "MATCH (r:Recall {id: '17265'}) RETURN r.date AS answer LIMIT 1",
     "expected": "2025-01-29"},
    {"id": "Q14", "persona": "quality team", "kind": "plant named on a recall (code)", "type": "plant_code",
     "question": "RappelConso recall notice 23907 (Carrefour Le Marché salmon teriyaki onigiri) identifies the plant by "
                 "its health mark. What is that plant's health-mark code?",
     "cypher": "MATCH (:Recall {id: '23907'})-[:AT_PLANT]->(pl:Plant) RETURN pl.code AS answer LIMIT 10",
     "expected": "FR-41-059-003"},
    {"id": "Q15", "persona": "quality team", "kind": "company behind a recall", "type": "name",
     "question": "Which company operates the plant named on RappelConso recall notice 23907 (Carrefour Le Marché "
                 "salmon teriyaki onigiri)? Give the company name.",
     "cypher": "MATCH (:Recall {id: '23907'})-[:AT_PLANT]->(pl:Plant) RETURN pl.name AS answer LIMIT 10",
     "expected": "FOODIZ FRESH",
     "accept": ["foodiz"]},
    {"id": "Q16", "persona": "quality team", "kind": "sister products count for a recall", "type": "count",
     "question": "RappelConso recall notice 17265 (Petit Prix Morbier) names a plant by its health mark. How many other "
                 "products (distinct barcodes listed in Open Food Facts) come from that same plant, not counting the "
                 "product the notice recalls?",
     "cypher": _SIS + "RETURN count(DISTINCT o) AS answer",
     "params": {"rid": "17265"},
     "expected": 142},
    {"id": "Q17", "persona": "quality team", "kind": "sister products already recalled", "type": "count",
     "question": "Among the products made at the plant named on RappelConso recall notice 17265 (other than the product "
                 "that notice recalls), how many had already been the subject of their own RappelConso notice on or "
                 "before the date of notice 17265?",
     "cypher": _SIS + "WITH DISTINCT r, o MATCH (o)<-[:RECALLS]-(r2:Recall) WHERE r2.id <> r.id AND r2.date <= r.date "
                      "RETURN count(DISTINCT o) AS answer",
     "params": {"rid": "17265"},
     "expected": 7},
    {"id": "Q18", "persona": "quality team", "kind": "sister products recalled later", "type": "list_barcode",
     "question": "Among the products made at the plant named on RappelConso recall notice 17265 (other than the product "
                 "that notice recalls), which ones were recalled only later: they have RappelConso notices of their "
                 "own, all published after notice 17265? List their barcodes.",
     "cypher": _SIS + "WITH DISTINCT r, o MATCH (o)<-[:RECALLS]-(r2:Recall) WHERE r2.id <> r.id "
                      "WITH r, o, collect(r2.date) AS ds WHERE all(x IN ds WHERE x > r.date) "
                      "RETURN o.code AS answer LIMIT 500",
     "params": {"rid": "17265"},
     "expected": ["3324440440361", "3324440456362", "3324440456669", "3324440459257", "3324440493008",
                  "3350030178024", "3596710333288", "3760074963249"]},
    {"id": "Q19", "persona": "quality team", "kind": "sister products sold in Germany", "type": "list_barcode",
     "question": "RappelConso recall notice 17265 (Petit Prix Morbier) names a plant. Which products from that plant, "
                 "other than the product the notice recalls, are sold in Germany? List their barcodes.",
     "cypher": _SIS + "AND EXISTS { MATCH (o)-[:SOLD_IN]->(:Country {name: 'Germany'}) } "
                      "RETURN DISTINCT o.code AS answer LIMIT 500",
     "params": {"rid": "17265"},
     "expected": ["20068073", "3760074963249", "4056489515876"]},
    {"id": "Q20", "persona": "quality team", "kind": "sister products of an allergen recall that contain the allergen",
     "type": "list_barcode",
     "question": "RappelConso notice 8761 (Blini tarama saumon offre découverte) was a recall for undeclared milk. Which "
                 "other products made at the same plant list milk among their allergens (as an ingredient, not just "
                 "'may contain' traces)? List their barcodes.",
     "cypher": _SIS + "AND 'milk' IN o.allergens RETURN DISTINCT o.code AS answer LIMIT 500",
     "params": {"rid": "8761"},
     "expected": ["3292070008186", "3292070008254", "3292070008308"]},
    {"id": "Q21", "persona": "quality team", "kind": "other recalls at the same plant", "type": "list_id",
     "question": "Which other RappelConso recall notices name the same plant as recall notice 23907 (Carrefour Le Marché "
                 "salmon teriyaki onigiri)? List the notice numbers.",
     "cypher": "MATCH (:Recall {id: '23907'})-[:AT_PLANT]->(pl:Plant)<-[:AT_PLANT]-(r2:Recall) WHERE r2.id <> '23907' "
               "RETURN DISTINCT r2.id AS answer LIMIT 500",
     "expected": ["22341"]},
    {"id": "Q22", "persona": "quality team", "kind": "sister products count for a recall", "type": "count",
     "question": "How many products (distinct barcodes listed in Open Food Facts) come from the plant named on "
                 "RappelConso recall notice 23907, not counting the product the notice recalls?",
     "cypher": _SIS + "RETURN count(DISTINCT o) AS answer",
     "params": {"rid": "23907"},
     "expected": 45},
    # ---------------------------------------------------------------- journalist: a health mark in hand
    {"id": "Q23", "persona": "journalist", "kind": "recall count of a plant", "type": "count",
     "question": "How many RappelConso recall notices name the plant with health mark FR 25.155.001 CE?",
     "cypher": "MATCH (r:Recall)-[:AT_PLANT]->(:Plant {code: 'FR-25-155-001'}) RETURN count(DISTINCT r) AS answer",
     "expected": 29},
    {"id": "Q24", "persona": "journalist", "kind": "brands out of one plant", "type": "list_text",
     "question": "Which brands have products made at the plant with health mark FR 17.421.007 CE? List the brand names.",
     "cypher": "MATCH (:Plant {code: 'FR-17-421-007'})<-[:MADE_AT]-(:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->"
               "(f:BrandFamily) RETURN DISTINCT f.name AS answer LIMIT 500",
     "expected": ["Larnaudie", "Maison Peneau", "Petit Navire"]},
    {"id": "Q25", "persona": "journalist", "kind": "products of a plant sold in Germany", "type": "list_barcode",
     "question": "Which products made at the plant with health mark FR 72.181.001 CE are sold in Germany? "
                 "List their barcodes.",
     "cypher": "MATCH (:Plant {code: 'FR-72-181-001'})<-[:MADE_AT]-(o:Product)-[:SOLD_IN]->(:Country {name: 'Germany'}) "
               "RETURN DISTINCT o.code AS answer LIMIT 500",
     "expected": ["3329770065482", "3329770077003", "3450970060455"]},
]

FORMAT = {
    "yesno": 'exactly "yes" or "no"',
    "list_id": 'a JSON list of notice numbers as strings, e.g. ["12345", "23456"] (use [] if there are none)',
    "list_barcode": 'a JSON list of barcodes as strings, e.g. ["3017620422003"] (use [] if there are none)',
    "list_additive": 'a JSON list of E-numbers as strings, e.g. ["E330"] (use [] if there are none)',
    "list_text": 'a JSON list of names as strings',
    "count": "an integer",
    "nova": "an integer",
    "nutriscore": 'one letter from "a" to "e"',
    "plant_code": 'the health-mark code as a string, e.g. "FR 00.000.000 CE"',
    "name": "a string",
    "date": 'a date as "YYYY-MM-DD"',
}


def _to_answer(qn, rows):
    vals = [r.get("answer") for r in rows]
    t = qn["type"]
    if t.startswith("list_"):
        return sorted({str(v) for v in vals if v not in (None, "")})
    v = vals[0] if vals else None
    if t == "yesno":
        return "yes" if v else "no"
    if t in ("count", "nova"):
        return int(v) if v is not None else None
    return v


def _live_rows(cypher, params):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "read_cypher", "arguments": {"statement": cypher, "parameters": params or {}}}}
    req = urllib.request.Request(LIVE + "/mcp", json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json", "accept": "application/json, text/event-stream"})
    d = json.load(urllib.request.urlopen(req, timeout=60))
    txt = d["result"]["content"][0]["text"]
    if d["result"].get("isError") or not txt.startswith("{"):
        raise RuntimeError(txt[:300])
    out = json.loads(txt)
    if out.get("error"):
        raise RuntimeError(out["error"])
    return out["rows"]


def compute(source, path=None):
    if source == "local":
        os.environ["GT_STORE"] = path
        from gtdb import q
        run = lambda c, p: q(c, p)
    else:
        run = _live_rows
    out = {}
    for qn in QUESTIONS:
        out[qn["id"]] = _to_answer(qn, run(qn["cypher"], qn.get("params")))
    return out


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or args[0] not in ("--live", "--local"):
        sys.exit(__doc__)
    got = compute("local", args[1]) if args[0] == "--local" else compute("live")
    drift = 0
    for qn in QUESTIONS:
        ok = got[qn["id"]] == qn["expected"]
        drift += not ok
        print(f'{qn["id"]} {"OK   " if ok else "DRIFT"} {json.dumps(got[qn["id"]], ensure_ascii=False)}')
    print(f"{len(QUESTIONS)} questions, {drift} drift(s) vs frozen expected values")
    if "--write" in args:
        gt = [{**{k: qn[k] for k in ("id", "persona", "kind", "type", "question", "cypher")},
               "params": qn.get("params", {}), "answer": got[qn["id"]], "accept": qn.get("accept", []),
               "format": FORMAT[qn["type"]]} for qn in QUESTIONS]
        with open(os.path.join(HERE, "ground_truth.json"), "w") as f:
            json.dump({"source": args[0][2:], "store_build": "v7 (2026-12-09)", "questions": gt}, f, ensure_ascii=False, indent=1)
        print("wrote ground_truth.json")
