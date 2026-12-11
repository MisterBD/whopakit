"""Brand recall record counted by incident (episode) instead of by notice.

Reads a read-only copy of the Relate store (never the live one) and data/recall_details.json, then writes
static/data/brand-episodes.json and a full detail file for the report.

The notices of a brand family are exactly those of the recall record of /api/brand/<key> (brands.py): French notices
(country FR or empty) linked by a barcode of one of its products (RECALLS) or by the brand field (NAMES_BRAND).

Episode rule (one incident): two notices of the same brand family belong to the same episode when they are published
at most WINDOW days apart (chained: each notice within WINDOW days of the previous one of the episode) AND they share a
plant (health mark on the notice or plant of the recalled barcode) OR the same cause (hazard, with the pathogen, the
allergen, or ethylene oxide as detail). Notices of one brand on the same day with neither a common plant nor a common
cause stay apart.

Usage: python3 brand_episodes.py STORE.rl RECALL_DETAILS.json OUT_STATIC_JSON OUT_DETAIL_JSON
"""
import collections, datetime, json, os, re, sys

os.environ.setdefault("RELATE_TELEMETRY", "0")
import relate

WINDOW = 7
FRENCH = "(r.country IS NULL OR r.country = 'FR')"
NOT_A_BRAND = {"sans-marque", "marque-distributeur", "neutre", "divers", "na", "non", "aucune", "autre", "generique",
               "generic", "no-brand", "unbranded", "sin-marca", "ohne-marke", "senza-marchio", "x", "none"}
ETO = re.compile(r"oxyde d.?[ée]thyl|[ée]thyl[eè]ne|\beto\b|2-chloro", re.I)
HAZ_RE = [("listeria", r"list[eé]ri"), ("salmonella", r"salmonel"), ("e_coli", r"\be\.?\s?coli\b|escherichia|\bstec\b"),
          ("allergen", r"allerg|non (?:d[ée]clar|mentionn)"), ("foreign_body", r"corps? [ée]trangers?|morceaux? d|fragments? d|bris de verre"),
          ("chemical", r"pesticid|chimi|aflatox|mycotox|ochratox|histamin|alcalo|r[ée]sidus")]


def d(s):
    return datetime.date.fromisoformat(str(s)[:10])


def cause_of(r):
    h = (r.get("hazard") or "").strip()
    txt = " ".join(str(r.get(k) or "") for k in ("reason", "risk", "title"))
    if h == "chemical" or (not h and ETO.search(txt)):
        return "chemical:eto" if ETO.search(txt) else "chemical"
    if h == "microbiological":
        return "micro:" + (r.get("pathogen") or "other")
    if h == "allergen":
        return "allergen:" + (r.get("allergen") or "undeclared")
    if h:
        return h
    for k, rx in HAZ_RE:
        if re.search(rx, txt, re.I):
            return k
    words = re.findall(r"[a-zà-ÿ]+", (r.get("reason") or "").lower())
    return "text:" + " ".join(words[:6]) if words else "unknown"


def main():
    store, details_f, out_static, out_detail = sys.argv[1:5]
    db = relate.connect(store, read_only=True)

    def q(c, p=None):
        return [{k: row[k] for k in row.keys()} for row in db.execute(c, p or {})]

    fams = {r["key"]: r for r in q("""
MATCH (f:BrandFamily)<-[:IN_FAMILY]-(:Brand)<-[:HAS_BRAND]-(p:Product)
RETURN f.key AS key, f.name AS name, count(DISTINCT p) AS products""")}
    fr = {r["key"]: r for r in q("""
MATCH (:Country {code: 'FR'})<-[:SOLD_IN]-(p:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
WITH f, p
MATCH (p)-[:MADE_AT]->(pl:Plant)
RETURN f.key AS key, count(DISTINCT p) AS products_fr, count(DISTINCT pl) AS plants_fr""")}
    by_code = {r["key"]: set(r["ids"]) for r in q(f"""
MATCH (r:Recall)-[:RECALLS]->(:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily) WHERE {FRENCH}
RETURN f.key AS key, collect(DISTINCT r.id) AS ids""")}
    by_name = {r["key"]: set(r["ids"]) for r in q(f"""
MATCH (r:Recall)-[:NAMES_BRAND]->(f:BrandFamily) WHERE {FRENCH}
RETURN f.key AS key, collect(DISTINCT r.id) AS ids""")}
    notices = {r["id"]: r for r in q(f"""
MATCH (r:Recall) WHERE {FRENCH}
RETURN r.id AS id, r.date AS date, r.title AS title, r.brand AS brand, r.reason AS reason, r.risk AS risk,
       r.hazard AS hazard, r.pathogen AS pathogen, r.allergen AS allergen, r.health_mark AS health_mark,
       r.gtins_n AS gtins_n, r.category AS category""")}
    plants = collections.defaultdict(set)
    for r in q(f"MATCH (r:Recall)-[:AT_PLANT]->(pl:Plant) WHERE {FRENCH} RETURN r.id AS id, pl.code AS plant"):
        plants[r["id"]].add(r["plant"])
    for r in q(f"MATCH (r:Recall)-[:RECALLS]->(:Product)-[:MADE_AT]->(pl:Plant) WHERE {FRENCH} RETURN DISTINCT r.id AS id, pl.code AS plant"):
        plants[r["id"]].add(r["plant"])
    details = json.load(open(details_f))

    out, detail = {}, {}
    for k in sorted(set(by_code) | set(by_name)):
        if k not in fams:
            continue
        ids = by_code.get(k, set()) | by_name.get(k, set())
        rows = sorted((notices[i] for i in ids if i in notices and notices[i]["date"]), key=lambda r: (str(r["date"]), r["id"]))
        if not rows:
            continue
        eps = []
        for r in rows:
            c, pl, day = cause_of(r), plants.get(r["id"], set()), d(r["date"])
            hit = [e for e in eps if (day - e["last"]).days <= WINDOW and (e["plants"] & pl or c in e["causes"])]
            if hit:
                e = hit[0]
                for o in hit[1:]:   # a notice that ties two open episodes merges them
                    e["ids"] += o["ids"]; e["plants"] |= o["plants"]; e["causes"] |= o["causes"]
                    e["first"] = min(e["first"], o["first"]); eps.remove(o)
            else:
                e = {"ids": [], "plants": set(), "causes": set(), "first": day, "last": day}
                eps.append(e)
            e["ids"].append(r["id"]); e["plants"] |= pl; e["causes"].add(c); e["last"] = max(e["last"], day)
        # products the notices list: distinct GTINs of their lots, a notice without any GTIN counts its title once
        gt, nogt = set(), set()
        for r in rows:
            lots = (details.get(r["id"]) or {}).get("lots") or []
            g = {str(x.get("gtin") or "").strip() for x in lots} - {""}
            if g:
                gt |= g
            else:
                nogt.add((r["title"] or r["id"]).strip().lower())
        n_products = len(gt) + len(nogt)
        eps.sort(key=lambda e: (-len(e["ids"]), e["first"]))
        big = eps[0]
        f = fr.get(k, {})
        out[k] = [len(rows), len(eps), n_products, len(big["ids"]), big["first"].isoformat(), sorted(big["causes"])[0]]
        detail[k] = {"name": fams[k]["name"], "products_fr": f.get("products_fr", 0), "plants_fr": f.get("plants_fr", 0),
                     "notices": len(rows), "by_barcode": len(by_code.get(k, set())), "by_name": len(by_name.get(k, set())),
                     "episodes": len(eps), "products_listed": n_products, "gtins": len(gt), "no_gtin_titles": len(nogt),
                     "same_day_max": max(collections.Counter(str(r["date"])[:10] for r in rows).values()),
                     "episode_list": [{"first": e["first"].isoformat(), "last": e["last"].isoformat(), "notices": len(e["ids"]),
                                       "plants": sorted(e["plants"])[:6], "causes": sorted(e["causes"]), "ids": e["ids"][:60]}
                                      for e in sorted(eps, key=lambda e: e["first"])],
                     "brands_field": collections.Counter((notices[i]["brand"] or "").strip() for i in ids if i in notices).most_common(6)}
    dates = sorted(str(r["date"])[:10] for r in notices.values() if r["date"])
    meta = {"what": "Recall record of each brand family counted by incident (episode) as well as by notice. "
                    "Key: brand family key; value: [notices, episodes, products listed, notices in the biggest episode, "
                    "first day of the biggest episode, its cause].",
            "rule": f"Notices of the same brand family published at most {WINDOW} days apart (chained) that share a plant "
                    "or the same cause form one episode.",
            "notices": "French notices (RappelConso) of the brand's recall record: barcode of one of its products, or brand "
                       "field naming it. Same set as /api/brand/<key>.",
            "products": "Distinct GTINs listed in the lots of the notices; a notice without a GTIN counts its title once.",
            "window_days": WINDOW, "period": [dates[0], dates[-1]], "generated": datetime.date.today().isoformat(),
            "families": len(out), "source": "RappelConso (Licence Ouverte 2.0), Open Food Facts (ODbL)"}
    os.makedirs(os.path.dirname(out_static), exist_ok=True)
    with open(out_static, "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "brands": out}, fh, ensure_ascii=False, separators=(",", ":"))
    with open(out_detail, "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "brands": detail}, fh, ensure_ascii=False, indent=1)
    tot_n = sum(v[0] for v in out.values()); tot_e = sum(v[1] for v in out.values())
    print(f"families {len(out)}, notices {tot_n}, episodes {tot_e}, ratio {tot_n / max(1, tot_e):.2f}")


if __name__ == "__main__":
    main()
