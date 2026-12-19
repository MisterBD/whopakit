"""Brand families: one page per brand family or supermarket own label (#/brand/<key>), a ranking (#/brands),
and the RECALL RECORD of each family. Plain Cypher on the same Relate store, no AI.

Recall record, the method (also sent to the page, so the page can show it):
- Recalls: official French recall notices (RappelConso, published since April 2021) linked to the family, either by barcode
  (the notice lists the barcode of one of its products in our graph: (:Recall)-[:RECALLS]->(:Product)) or by name (the
  brand field of the notice names the family, e.g. "Auchan le poissonnier" -> Auchan: (:Recall)-[:NAMES_BRAND]->
  (:BrandFamily), made by the build). One incident can produce several notices (one per product).
- Elsewhere in Europe: notices of the other countries' authorities that name the family or list the barcode of one of its
  products are listed apart, with their country. They never enter the rate (the rate is about the French market).
- Size: its products sold in France according to Open Food Facts. RappelConso only covers the French market, so products
  sold elsewhere would lower the rate for no reason.
- Rates: notices per 1,000 of those products, and notices per plant (plants that make those products).
- Peers: the PEERS brand families closest in size (log scale), among families with at least MIN_SIZE products sold in France.
  A bigger catalogue naturally collects more notices: comparing rates with families of about the same size is the point.
- Grade (percentile of its rate among peers, mid-rank for ties):
  'more'    at or above the 75th percentile, with at least 3 notices;
  'fewer'   at or below the 25th percentile, when the peer median rate would predict at least 3 notices for its size;
  'typical' otherwise (in the usual range, or too few notices to tell it apart);
  'small'   under MIN_SIZE products sold in France: no grade;
  'variant' a corporate name variant of a bigger family ('groupe-casino'): notices name the main family, no grade.
It is not a safety rating: notices depend on controls, on how a recall is worded, on the product mix (raw milk cheese and
fresh meat are recalled more than biscuits) and on how well Open Food Facts covers the brand.
"""
import bisect, collections, math, re, statistics

from fastapi import APIRouter, HTTPException, Query

router = APIRouter()

MIN_SIZE = 50      # products sold in France, to get a grade and to be a peer
PEERS = 40         # brand families closest in size
NOT_A_BRAND = {"sans-marque", "marque-distributeur", "neutre", "divers", "na", "non", "aucune", "autre", "generique",
               "generic", "no-brand", "unbranded", "sin-marca", "ohne-marke", "senza-marchio", "x", "none"}
_FAM = "(f:BrandFamily {key: $key})<-[:IN_FAMILY]-(:Brand)<-[:HAS_BRAND]-"
FRENCH = "(r.country IS NULL OR r.country = 'FR')"   # the recall record (rate, grade) is about the French market
# a lifted recall (store v11e) counts nowhere: neither in the record nor in the counts of a page; lists keep it, with its
# status (app.reply)
ACTIVE = "coalesce(r.status, '') <> 'lifted'"
_EU_FIELDS = ("r.id AS id, r.date AS date, r.title AS title, r.title_en AS title_en, r.lang AS lang, r.country AS country, "
              "r.authority AS authority, r.url AS url, r.link AS link, r.image AS image")


def _A():
    import app as A  # the app module is fully loaded by the time a request comes in
    return A


def _slug(s):
    return _A().slug(s or "")


def _median(xs):
    return round(statistics.median(xs), 2) if xs else None


def _pct_rank(v, sorted_vals):
    """Mid-rank percentile of v among sorted values (ties count half)."""
    if not sorted_vals:
        return None
    lo, hi = bisect.bisect_left(sorted_vals, v), bisect.bisect_right(sorted_vals, v)
    return round((lo + 0.5 * (hi - lo)) / len(sorted_vals), 3)


def _notice_families(brand_text, keys, size):
    """Family keys named by the brand field of a notice: exact key, alias (family_of), then a known family that is a prefix
    of it ('le-gaulois-pro' -> 'le-gaulois'), for families of 20+ products only (short generic words stay out)."""
    out = []
    for fk, _name in _A()._brand_families(brand_text):
        hit = fk if fk in keys and fk not in NOT_A_BRAND else None
        if not hit:
            parts = fk.split("-")
            for i in range(len(parts) - 1, 0, -1):
                c = "-".join(parts[:i])
                if c in keys and c not in NOT_A_BRAND and len(c) >= 4 and size.get(c, 0) >= 20:
                    hit = c
                    break
        if hit and hit not in out:
            out.append(hit)
    return out


def _index():
    """Every brand family: size, plants, linked notices, rates, peers and grade. Computed once (about 2 s), then cached."""
    A = _A()

    def go():
        q = A.Q()
        size = {r["key"]: r for r in q("""
MATCH (f:BrandFamily)<-[:IN_FAMILY]-(:Brand)<-[:HAS_BRAND]-(p:Product)
RETURN f.key AS key, f.name AS name, count(DISTINCT p) AS products""")}
        fr = {r["key"]: r for r in q("""
MATCH (:Country {code: 'FR'})<-[:SOLD_IN]-(p:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
WITH f, p
MATCH (p)-[:MADE_AT]->(pl:Plant)
RETURN f.key AS key, count(DISTINCT p) AS products_fr, count(DISTINCT pl) AS plants_fr""")}
        by_code = collections.defaultdict(set)
        for r in q(f"""
MATCH (r:Recall)-[:RECALLS]->(:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
WHERE {FRENCH} AND {ACTIVE}
RETURN f.key AS key, collect(DISTINCT r.id) AS ids"""):
            by_code[r["key"]] = set(r["ids"])
        notices = q(f"""
MATCH (r:Recall) WHERE {FRENCH} AND {ACTIVE}
RETURN r.id AS id, r.date AS date, r.brand AS brand""")
        by_name = collections.defaultdict(set)
        for r in q(f"""
MATCH (r:Recall)-[:NAMES_BRAND]->(f:BrandFamily)
WHERE {FRENCH} AND {ACTIVE}
RETURN f.key AS key, collect(DISTINCT r.id) AS ids"""):
            by_name[r["key"]] = set(r["ids"])
        if not by_name:   # a store built before NAMES_BRAND: the brand field is matched here, as before
            n_all = {k: v["products"] for k, v in size.items()}
            for r in notices:
                for k in _notice_families(r["brand"], size, n_all):
                    by_name[k].add(r["id"])
        dates = sorted(str(r["date"])[:10] for r in notices if r["date"])
        fams = {}
        for k, s in size.items():
            f = fr.get(k, {})
            ids = by_code.get(k, set()) | by_name.get(k, set())
            nfr, npl = f.get("products_fr", 0), f.get("plants_fr", 0)
            fams[k] = {"key": k, "name": s["name"], "products": s["products"], "products_fr": nfr, "plants_fr": npl,
                       "recalls": len(ids), "by_barcode": len(by_code.get(k, ())), "by_name": len(by_name.get(k, ())),
                       "rate": round(1000 * len(ids) / nfr, 2) if nfr else None,
                       "per_plant": round(len(ids) / npl, 3) if npl else None}
        graded = sorted((v for v in fams.values() if v["products_fr"] >= MIN_SIZE and v["key"] not in NOT_A_BRAND),
                        key=lambda v: v["products_fr"])
        # corporate name variants ('groupe-casino' next to 'casino'): notices name the main family, so the variant
        # would look spotless; it keeps its page but stays out of the ranking
        big = sorted((v for v in fams.values() if v["products_fr"] >= 20 and len(v["key"]) >= 4 and v["key"] not in NOT_A_BRAND),
                     key=lambda v: -v["products_fr"])
        corp = re.compile(r"(^|-)(groupe|group|distribution|filiale|marchandises|international|internationales|selection)(-|$)")
        for v in fams.values():
            if v["products_fr"] >= 20 and corp.search(v["key"]):
                k = "-" + v["key"] + "-"
                main = next((b for b in big if b["key"] != v["key"] and b["products_fr"] > v["products_fr"]
                             and "-" + b["key"] + "-" in k), None)
                if main:
                    v["variant_of"] = {"key": main["key"], "name": main["name"]}
        pool = [v for v in graded if not v.get("variant_of")]
        for v in graded:
            # the PEERS families nearest in size (log scale), name variants left out
            lv = math.log(v["products_fr"])
            peers = sorted((p for p in pool if p is not v), key=lambda p: (abs(math.log(p["products_fr"]) - lv), p["key"]))[:PEERS]
            if not peers:   # a small store (examples/morbier.rl): nothing to compare with, no grade (shown as 'small')
                continue
            rates = sorted(p["rate"] for p in peers)
            med = _median(rates)
            pct = _pct_rank(v["rate"], rates)
            expected = (med or 0) * v["products_fr"] / 1000
            grade = ("variant" if v.get("variant_of") else
                     "more" if pct >= 0.75 and v["recalls"] >= 3 else
                     "fewer" if pct <= 0.25 and expected >= 3 else "typical")
            v["record"] = {"grade": grade, "percentile": pct, "peer_median": med,
                           "peer_p25": round(rates[len(rates) // 4], 2), "peer_p75": round(rates[(3 * len(rates)) // 4], 2),
                           "peer_median_per_plant": _median([p["per_plant"] for p in peers if p["per_plant"] is not None]),
                           "peers": len(peers), "peer_size_min": min(p["products_fr"] for p in peers),
                           "peer_size_max": max(p["products_fr"] for p in peers), "expected_at_median": round(expected, 1)}
        method = {"sources": ["RappelConso (official French recall notices, Licence Ouverte 2.0)",
                              "Open Food Facts (products and brands, ODbL)"],
                  "period": {"from": dates[0] if dates else None, "to": dates[-1] if dates else None},
                  "notices": len(notices), "min_size": MIN_SIZE, "peers": PEERS, "graded": len(graded),
                  "size": "products sold in France (Open Food Facts)",
                  "link": "barcode of one of its products listed in the notice, or brand field of the notice naming it",
                  "elsewhere_in_europe": "notices of other countries are listed apart and never enter the rate",
                  "grade": {"more": "percentile >= 0.75 and at least 3 notices",
                            "fewer": "percentile <= 0.25 and the peer median rate predicts at least 3 notices",
                            "typical": "otherwise", "small": f"fewer than {MIN_SIZE} products sold in France",
                            "variant": "corporate name variant of a bigger family (e.g. Groupe Casino): notices name the main one"},
                  "not_a_safety_rating": True}
        return {"fams": fams, "by_code": by_code, "by_name": by_name, "graded": graded, "method": method, "queries": q.log}
    return A.cached(("brand_index",), go)


def _resolve(raw):
    """A family key from a key, a brand key, a slug of a name, or a family name."""
    A = _A()
    idx = _index()["fams"]
    s = (raw or "").strip()
    k = _slug(s)
    for c in (s.lower(), k, A.family_of(k) if k else ""):
        if c and c in idx:
            return c
    if k:
        rows, _ = A.run("MATCH (b:Brand {key: $k})-[:IN_FAMILY]->(f:BrandFamily) RETURN f.key AS key LIMIT 1", {"k": k})
        if rows:
            return rows[0]["key"]
    low = s.lower()
    for v in idx.values():
        if v["name"] and v["name"].lower() == low:
            return v["key"]
    return None


def _record(v, method):
    out = {k: v[k] for k in ("products", "products_fr", "plants_fr", "recalls", "by_barcode", "by_name", "rate", "per_plant")}
    out.update(v.get("record") or {"grade": "small"})
    if v.get("variant_of"):
        out["variant_of"] = v["variant_of"]
    out["method"] = method
    return out


def _dist(rows, field, keys):
    c = collections.Counter()
    for r in rows:
        x = r[field]
        x = str(x).lower() if x not in (None, "") else "unknown"
        c[x if x in keys else "unknown"] += 1
    return [{"k": k, "n": c.get(k, 0)} for k in keys + ["unknown"]]


_GLOBAL = None


def _global_profile(q):
    """Reference over all products, to read the brand's profile against."""
    global _GLOBAL
    if _GLOBAL is None:
        r = q("""
MATCH (p:Product)
RETURN avg(p.our_score) AS score_avg, count(p.our_score) AS scored,
       sum(CASE WHEN p.has_ingredients THEN 1 ELSE 0 END) AS with_ingredients,
       sum(CASE WHEN p.has_ingredients AND p.additive_risk_max IN ['moderate', 'high'] THEN 1 ELSE 0 END) AS risky,
       sum(CASE WHEN p.nova = 4 THEN 1 ELSE 0 END) AS nova4, count(p.nova) AS nova_known,
       sum(CASE WHEN p.nutriscore IN ['a', 'b'] THEN 1 ELSE 0 END) AS ns_ab,
       sum(CASE WHEN p.nutriscore IN ['a', 'b', 'c', 'd', 'e'] THEN 1 ELSE 0 END) AS ns_known""")[0]
        _GLOBAL = {"score_avg": round(r["score_avg"], 1) if r["score_avg"] is not None else None,
                   "share_risky": round(r["risky"] / r["with_ingredients"], 3) if r["with_ingredients"] else None,
                   "share_nova4": round(r["nova4"] / r["nova_known"], 3) if r["nova_known"] else None,
                   "share_ns_ab": round(r["ns_ab"] / r["ns_known"], 3) if r["ns_known"] else None}
    return _GLOBAL


@router.get("/api/brand/{key}")
def brand(key: str, lang: str = "en"):
    A = _A()
    fk = _resolve(key)
    if not fk:
        raise HTTPException(404, "brand family not found")

    def go():
        I = _index()
        v = I["fams"][fk]
        q = A.Q()
        p = {"key": fk}
        subs = q(f"""
MATCH (f:BrandFamily {{key: $key}})<-[:IN_FAMILY]-(b:Brand)<-[:HAS_BRAND]-(p:Product)
RETURN b.name AS name, count(DISTINCT p) AS products ORDER BY products DESC LIMIT 12""", p)
        plants = q(f"""
MATCH {_FAM}(p:Product)-[:MADE_AT]->(pl:Plant)
WITH pl, count(DISTINCT p) AS mine
RETURN pl.code AS code, pl.country AS country, pl.kind AS kind, mine AS products, pl.n_products AS plant_products,
       pl.n_families AS plant_families, pl.n_recalls AS plant_recalls
ORDER BY products DESC, plant_families DESC""", p)
        ids = sorted(I["by_code"].get(fk, set()) | I["by_name"].get(fk, set()))
        recs = q("""
MATCH (r:Recall) WHERE r.id IN $ids
OPTIONAL MATCH (r)-[:AT_PLANT]->(pl:Plant)
RETURN r.id AS id, r.date AS date, r.title AS title, r.reason AS reason, r.url AS url, r.image AS image, r.brand AS brand,
       collect(pl.code) AS plants
ORDER BY date DESC""", {"ids": ids}) if ids else []
        code_ids, name_ids = I["by_code"].get(fk, set()), I["by_name"].get(fk, set())
        for r in recs:
            r["via"] = "both" if r["id"] in code_ids and r["id"] in name_ids else "barcode" if r["id"] in code_ids else "name"
        # which plant each notice points at: the plant named on the notice, or the plant of the recalled product of this family
        here = collections.defaultdict(set)
        for r in recs:
            for c in r["plants"] or []:
                here[c].add(r["id"])
        for r in q(f"""
MATCH {_FAM}(p:Product)<-[:RECALLS]-(r:Recall), (p)-[:MADE_AT]->(pl:Plant)
WHERE {ACTIVE}
RETURN pl.code AS plant, collect(DISTINCT r.id) AS ids""", p):
            here[r["plant"]] |= set(r["ids"])
        for pl in plants:
            pl["recalls_here"] = len(here.get(pl["code"], ()))
        partners = q(f"""
MATCH {_FAM}(:Product)-[:MADE_AT]->(pl:Plant)
WITH DISTINCT pl
MATCH (pl)<-[:MADE_AT]-(o:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(g:BrandFamily)
WHERE g.key <> $key AND NOT g.key IN $skip
WITH g, pl, count(DISTINCT o) AS n
WITH g, count(pl) AS shared, sum(n) AS products, collect(pl.code) AS plants
RETURN g.key AS key, g.name AS name, shared, products, plants[0..8] AS plants
ORDER BY shared DESC, products DESC LIMIT 40""", {"key": fk, "skip": sorted(NOT_A_BRAND)})
        for g in partners:
            gv = I["fams"].get(g["key"])
            g["recalls"] = gv["recalls"] if gv else None
            g["grade"] = ((gv or {}).get("record") or {}).get("grade", "small")
        top = [pl["code"] for pl in plants[:8]]
        gfams = q("""
MATCH (pl:Plant) WHERE pl.code IN $codes
MATCH (pl)<-[:MADE_AT]-(o:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(g:BrandFamily)
WHERE g.key <> $key AND NOT g.key IN $skip
WITH g, pl, count(DISTINCT o) AS n
RETURN g.key AS key, g.name AS name, sum(n) AS products, collect(pl.code) AS plants
ORDER BY products DESC LIMIT 26""", {"codes": top, "key": fk, "skip": sorted(NOT_A_BRAND)}) if top else []
        sample = q(f"""
MATCH {_FAM}(p:Product)
WITH DISTINCT p
ORDER BY CASE WHEN p.image = '' THEN 1 ELSE 0 END, CASE WHEN p.nutriscore IN ['a', 'b', 'c', 'd', 'e'] THEN 0 ELSE 1 END, p.code
LIMIT 48
OPTIONAL MATCH (p)-[:MADE_AT]->(pl:Plant)
OPTIONAL MATCH (p)<-[:RECALLS]-(r:Recall) WHERE {ACTIVE}
OPTIONAL MATCH (p)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f2:BrandFamily)
OPTIONAL MATCH (p)-[:SOLD_IN]->(c:Country)
WITH p, collect(DISTINCT pl.code) AS plants, count(DISTINCT r) AS recalls, collect(DISTINCT f2.name) AS brands,
     collect(DISTINCT c.name) AS countries
RETURN p.code AS code, p.name AS name, p.image AS image, p.nutriscore AS nutriscore, p.nova AS nova,
       p.greenscore AS greenscore, p.our_score AS our_score, brands, countries, plants[0] AS plant, recalls""", p)
        prof = q(f"""
MATCH {_FAM}(p:Product)
WITH DISTINCT p
RETURN p.nutriscore AS ns, p.nova AS nova, p.greenscore AS gs, p.additive_risk_max AS risk,
       p.has_ingredients AS ing, p.our_score AS score""", p)
        ing = [r for r in prof if r["ing"]]
        scored = [r["score"] for r in prof if r["score"] is not None]
        nova_known = [r for r in prof if r["nova"] in (1, 2, 3, 4)]
        ns_known = [r for r in prof if (r["ns"] or "") in ("a", "b", "c", "d", "e")]
        profile = {"products": len(prof),
                   "nutriscore": _dist(prof, "ns", ["a", "b", "c", "d", "e"]),
                   "nova": _dist(prof, "nova", ["1", "2", "3", "4"]),
                   "greenscore": _dist(prof, "gs", ["a+", "a", "b", "c", "d", "e", "f"]),
                   "with_ingredients": len(ing),
                   "with_moderate_or_high": sum(1 for r in ing if r["risk"] in ("moderate", "high")),
                   "share_risky": round(sum(1 for r in ing if r["risk"] in ("moderate", "high")) / len(ing), 3) if ing else None,
                   "share_nova4": round(sum(1 for r in nova_known if r["nova"] == 4) / len(nova_known), 3) if nova_known else None,
                   "share_ns_ab": round(sum(1 for r in ns_known if r["ns"] in ("a", "b")) / len(ns_known), 3) if ns_known else None,
                   "score_avg": round(sum(scored) / len(scored), 1) if scored else None, "scored": len(scored),
                   "all_products": _global_profile(q)}
        # elsewhere in Europe: notices of other authorities naming the family or listing one of its barcodes (no rate)
        eu = {}
        for r in q(f"""
MATCH (r:Recall)-[:NAMES_BRAND]->(f:BrandFamily {{key: $key}}) WHERE NOT {FRENCH}
RETURN {_EU_FIELDS}, 'name' AS via
UNION
MATCH (r:Recall)-[:RECALLS]->(:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily {{key: $key}}) WHERE NOT {FRENCH}
RETURN {_EU_FIELDS}, 'barcode' AS via""", p):
            e = eu.setdefault(r["id"], dict(r))
            if e["via"] != r["via"]:
                e["via"] = "both"
        europe = sorted(eu.values(), key=lambda r: str(r["date"] or ""), reverse=True)
        europe_countries = collections.Counter(r["country"] for r in europe if not A.is_lifted(r["id"]))
        # v10 layers: who owns the family (and its group), and which groups operate the plants that make it
        owner = q(f"""
MATCH (f:BrandFamily {{key: $key}})-[o:OWNED_BY]->(c:Company)
RETURN {A.GROUP_FIELDS}, o.source AS source, o.confidence AS confidence, o.kind AS kind""", p)
        makers = q("""
MATCH (f:BrandFamily {key: $key})<-[:IN_FAMILY]-(:Brand)<-[:HAS_BRAND]-(pr:Product)-[:MADE_AT]->(pl:Plant)
      -[:OPERATED_BY]->(c:Company)
RETURN c.group_id AS group_id, c.group_name AS group_name, count(DISTINCT pl) AS plants, count(DISTINCT pr) AS products,
       collect(DISTINCT c.name)[0..4] AS operators
ORDER BY products DESC, group_name LIMIT 12""", p)
        q.log = list(I["queries"]) + q.log   # the record comes from the index queries: show them too
        return A.reply(q, family={"key": fk, "name": v["name"], "products": v["products"], "products_fr": v["products_fr"],
                                  "brands": subs},
                       record=_record(v, I["method"]), plants=plants[:60], plants_total=len(plants),
                       recalls=recs[:80], recalls_total=len(recs), partners=partners,
                       europe=europe[:60], europe_total=sum(1 for r in europe if not A.is_lifted(r["id"])),
                       europe_countries=[{"code": c, "n": n} for c, n in europe_countries.most_common()],
                       graph={"plants": top, "families": gfams}, products=sample, profile=profile,
                       groups=owner, maker_groups=makers)
    return A.cached(("brand", fk), go)


@router.get("/api/brands/top")
def brands_top(min_size: int = Query(100, alias="min"), limit: int = 20):
    """Ranking of brand families by notices per 1,000 products sold in France, for families of at least `min` such products."""
    A = _A()
    mn = max(MIN_SIZE, min(min_size, 2000))
    limit = max(5, min(limit, 50))

    def go():
        I = _index()
        rows = [v for v in I["graded"] if v["products_fr"] >= mn and not v.get("variant_of")]
        def row(v):
            r = v["record"]
            return {"key": v["key"], "name": v["name"], "products_fr": v["products_fr"], "plants_fr": v["plants_fr"],
                    "recalls": v["recalls"], "rate": v["rate"], "per_plant": v["per_plant"], "grade": r["grade"],
                    "percentile": r["percentile"], "peer_median": r["peer_median"]}
        most = sorted(rows, key=lambda v: (-v["rate"], -v["products_fr"]))[:limit]
        fewest = sorted(rows, key=lambda v: (v["rate"], -v["products_fr"]))[:limit]
        biggest = sorted(rows, key=lambda v: -v["products_fr"])[:limit]
        grades = collections.Counter(v["record"]["grade"] for v in rows)
        q = A.Q()
        q.log = list(I["queries"])
        return A.reply(q, min=mn, families=len(rows), grades=dict(grades), median_rate=_median([v["rate"] for v in rows]),
                       most=[row(v) for v in most], fewest=[row(v) for v in fewest], biggest=[row(v) for v in biggest],
                       method=I["method"])
    return A.cached(("brands_top", mn, limit), go)

