"""Brand recall record counted by INCIDENT, compared with the brand families closest in size.

Same size, same peers and same grade rule as brands.py (the /api/brand record), but the rate is incidents per 1,000
products sold in France instead of notices per 1,000. Incidents come from static/data/brand-episodes.json (notices of a
brand at most 7 days apart that share a plant or a cause count once).

Reads a read-only copy of the Relate store (never the live one). Writes static/data/brand-incidents.json:
  brands: key -> [name, products_fr, notices, incidents, inc_rate, grade, percentile, peer_median, p25, p75, peers,
                  peer_size_min, peer_size_max, variant(0/1), peers strictly lower]
Only the graded families (at least MIN_SIZE products sold in France): the others get no comparison anyway.

Usage: python3 brand_incidents.py STORE.rl BRAND_EPISODES.json OUT.json
"""
import bisect, collections, json, math, os, re, statistics, sys

os.environ.setdefault("RELATE_TELEMETRY", "0")
import relate

MIN_SIZE, PEERS = 50, 40
FRENCH = "(r.country IS NULL OR r.country = 'FR')"
NOT_A_BRAND = {"sans-marque", "marque-distributeur", "neutre", "divers", "na", "non", "aucune", "autre", "generique",
               "generic", "no-brand", "unbranded", "sin-marca", "ohne-marke", "senza-marchio", "x", "none"}


def med(xs):
    return round(statistics.median(xs), 2) if xs else None


def pct_rank(v, s):
    lo, hi = bisect.bisect_left(s, v), bisect.bisect_right(s, v)
    return round((lo + 0.5 * (hi - lo)) / len(s), 3)


def main():
    store, eps_f, out = sys.argv[1:4]
    eps = json.load(open(eps_f))["brands"]
    db = relate.connect(store, read_only=True)

    def q(c):
        return [{k: row[k] for k in row.keys()} for row in db.execute(c, {})]

    size = {r["key"]: r for r in q("""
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

    fams, mismatch = {}, []
    for k, s in size.items():
        nfr = fr.get(k, {}).get("products_fr", 0)
        n = len(by_code.get(k, set()) | by_name.get(k, set()))
        e = eps.get(k)
        if n == 0:
            inc = 0
        elif isinstance(e, list) and int(e[0]) == n:
            inc = int(e[1])
        else:
            inc = None   # the episodes file does not match the store: no incident record for this family
            mismatch.append(k)
        fams[k] = {"key": k, "name": s["name"], "products_fr": nfr, "recalls": n, "incidents": inc,
                   "rate": round(1000 * n / nfr, 2) if nfr else None,
                   "inc_rate": round(1000 * inc / nfr, 2) if nfr and inc is not None else None}
    graded = sorted((v for v in fams.values() if v["products_fr"] >= MIN_SIZE and v["key"] not in NOT_A_BRAND),
                    key=lambda v: v["products_fr"])
    big = sorted((v for v in fams.values() if v["products_fr"] >= 20 and len(v["key"]) >= 4 and v["key"] not in NOT_A_BRAND),
                 key=lambda v: -v["products_fr"])
    corp = re.compile(r"(^|-)(groupe|group|distribution|filiale|marchandises|international|internationales|selection)(-|$)")
    for v in fams.values():
        if v["products_fr"] >= 20 and corp.search(v["key"]):
            kk = "-" + v["key"] + "-"
            main_ = next((b for b in big if b["key"] != v["key"] and b["products_fr"] > v["products_fr"]
                          and "-" + b["key"] + "-" in kk), None)
            if main_:
                v["variant_of"] = main_["key"]
    pool = [v for v in graded if not v.get("variant_of") and v["inc_rate"] is not None]
    outb = {}
    for v in graded:
        if v["inc_rate"] is None:
            continue
        lv = math.log(v["products_fr"])
        peers = sorted((p for p in pool if p is not v), key=lambda p: (abs(math.log(p["products_fr"]) - lv), p["key"]))[:PEERS]
        if not peers:
            continue
        rates = sorted(p["inc_rate"] for p in peers)
        m = med(rates)
        pc = pct_rank(v["inc_rate"], rates)
        expected = (m or 0) * v["products_fr"] / 1000
        grade = ("variant" if v.get("variant_of") else
                 "more" if pc >= 0.75 and v["incidents"] >= 3 else
                 "fewer" if pc <= 0.25 and expected >= 3 else "typical")
        outb[v["key"]] = [v["name"], v["products_fr"], v["recalls"], v["incidents"], v["inc_rate"], grade, pc, m,
                          round(rates[len(rates) // 4], 2), round(rates[(3 * len(rates)) // 4], 2), len(peers),
                          min(p["products_fr"] for p in peers), max(p["products_fr"] for p in peers),
                          1 if v.get("variant_of") else 0, bisect.bisect_left(rates, v["inc_rate"])]
    meta = {"what": "Recall record of each graded brand family counted by incident, against the 40 brand families closest "
                    "in size (same peers as /api/brand). Value: [name, products sold in France, notices, incidents, "
                    "incidents per 1,000 products, grade, percentile, peer median, peer p25, peer p75, peers, peer size min, "
                    "peer size max, name variant, peers with a strictly lower rate].",
            "grade": "more: percentile >= 0.75 and at least 3 incidents; fewer: percentile <= 0.25 and the peer median "
                     "predicts at least 3 incidents; typical otherwise.",
            "min_size": MIN_SIZE, "peers": PEERS, "families": len(outb), "episodes": "static/data/brand-episodes.json",
            "mismatch": len(mismatch)}
    json.dump({"meta": meta, "brands": outb}, open(out, "w"), ensure_ascii=False, separators=(",", ":"))
    print("graded", len(graded), "written", len(outb), "mismatch", len(mismatch), mismatch[:20])


if __name__ == "__main__":
    main()
