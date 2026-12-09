"""Same Plant MVP: FastAPI over an embedded Relate graph store.

Run: RELATE_TELEMETRY=0 uvicorn app:app --host 127.0.0.1 --port 8000 (or ./run.sh)
Optional: SP_STORE=/path/to/store.rl (default: store/sameplant.rl).
"""
import concurrent.futures, datetime, json, os, re, threading, time

os.environ.setdefault("RELATE_TELEMETRY", "0")
import relate
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import collections

from build import normalize_plant_code, slug, family_of

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.environ.get("SP_STORE") or os.path.join(HERE, "store", "sameplant.rl")

app = FastAPI(title="Same Plant")
os.makedirs(os.path.join(HERE, "static"), exist_ok=True)
app.mount("/static", StaticFiles(directory=os.path.join(HERE, "static")), name="static")
FEATURED_RECALLS = ["17265"]  # Petit Prix Morbier AOP, plant FR-25-155-001 (demo case)
_lock = threading.Lock()
# Relate connections are thread-affine: one dedicated thread owns the connection, every query goes through it.
_exec = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="relate")
_db = _exec.submit(relate.connect, STORE).result()
_cache = {}


def _clean(v):
    if isinstance(v, (datetime.date, datetime.datetime)):
        return v.isoformat()
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    if isinstance(v, str):
        return v.replace("\u2014", "-").replace("\u2013", "-")  # no em or en dashes in the UI, even from data
    return v


def run(cypher, params=None):
    t = time.time()
    def _go():
        return [_clean({k: r[k] for k in r.keys()}) for r in _db.execute(cypher, params or {})]
    with _lock:
        rows = _exec.submit(_go).result()
    return rows, round((time.time() - t) * 1000, 1)


class Q:
    """Collects the exact Cypher sent to Relate, to show it in the UI."""

    def __init__(self):
        self.log = []

    def __call__(self, cypher, params=None):
        rows, ms = run(cypher, params)
        self.log.append({"cypher": cypher.strip(), "params": params or {}, "ms": ms, "rows": len(rows)})
        return rows


def cached(key, fn):
    if key not in _cache:
        _cache[key] = fn()
    return _cache[key]


def reply(q, **data):
    return JSONResponse({"data": data, "queries": q.log})


@app.get("/")
def index():
    return FileResponse(os.path.join(HERE, "static", "index.html"))


@app.get("/api/stats")
def stats():
    def go():
        q = Q()
        rows = q("""
MATCH (n)
RETURN labels(n)[0] AS label, count(*) AS n""")
        counts = {r["label"]: r["n"] for r in rows}
        rel = q("""
MATCH ()-[r]->()
RETURN count(r) AS rels""")
        meta = {}
        try:
            meta = json.load(open(os.path.join(HERE, "store", "build-meta.json")))
        except OSError:
            pass
        return reply(q, counts=counts, relationships=rel[0]["rels"] if rel else 0, meta=meta)
    return cached("stats", go)


@app.get("/api/plants/top")
def plants_top(limit: int = 40):
    limit = max(5, min(limit, 100))

    def go():
        q = Q()
        rows = q("""
MATCH (pl:Plant {kind: 'approved'})
WITH pl ORDER BY pl.n_families DESC, pl.n_countries DESC LIMIT $limit
MATCH (pl)<-[:MADE_AT]-(:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
WITH pl, f, count(*) AS n ORDER BY n DESC
WITH pl, collect(f.name)[0..6] AS sample_families
RETURN pl.code AS plant, pl.country AS country, pl.n_families AS families, pl.n_brands AS brands,
       pl.n_countries AS countries, pl.n_products AS products, pl.n_recalls AS recalls, sample_families
ORDER BY families DESC, countries DESC""", {"limit": limit})
        return reply(q, plants=rows)
    return cached(("top", limit), go)


# ---------------------------------------------------------------- scores and allergens (Open Food Facts, ODbL)
EU14 = ("milk", "gluten", "eggs", "soybeans", "fish", "nuts", "peanuts", "mustard", "sulphur-dioxide-and-sulphites",
        "celery", "crustaceans", "molluscs", "sesame-seeds", "lupin")
# Allergens named in a French RappelConso notice (reason or title) -> EU 14 keys
ALLERGEN_FR = {
    "milk": r"\blait\b|lactose|prot[ée]ines? de lait", "peanuts": r"arachide", "gluten": r"gluten|\bbl[ée]\b|froment",
    "nuts": r"fruits? [àa] coques?|noisette|\bnoix\b(?! de coco)|amande|pistache|cajou",
    "soybeans": r"\bsoja\b", "sesame-seeds": r"s[ée]same", "mustard": r"moutarde", "celery": r"c[ée]leri",
    "eggs": r"\b(?:œ|oe)ufs?\b", "fish": r"\bpoissons?\b", "crustaceans": r"crustac[ée]", "molluscs": r"mollusque",
    "lupin": r"\blupin", "sulphur-dioxide-and-sulphites": r"sulfite"}


def allergens_in_notice(reason, title):
    txt = ((reason or "") + " " + (title or "")).lower()
    if not re.search(r"allerg", txt):
        return []
    txt = re.sub(r"noix de (?:saint|st)[- ]jacques", "", txt)
    return [a for a in EU14 if re.search(ALLERGEN_FR[a], txt)]


def plant_scores(q, code):
    """Distribution of Nutri-Score, NOVA and Green-Score over ALL products of a plant, plus the allergens it handles."""
    rows = q("""
MATCH (pl:Plant {code: $code})<-[:MADE_AT]-(p:Product)
RETURN p.nutriscore AS ns, p.nova AS nova, p.greenscore AS gs, p.allergens AS al, p.traces AS tr,
       p.has_allergen_info AS info""", {"code": code})
    ns, nova, gs = collections.Counter(), collections.Counter(), collections.Counter()
    contains, traces = collections.Counter(), collections.Counter()
    n_info = 0
    for r in rows:
        ns[r["ns"] or "unknown"] += 1
        nova[str(r["nova"]) if r["nova"] else "unknown"] += 1
        gs[r["gs"] or "unknown"] += 1
        if r["info"]:
            n_info += 1
            contains.update(r["al"] or [])
            traces.update(r["tr"] or [])
    order = lambda keys, c: [{"k": k, "n": c.get(k, 0)} for k in keys]
    return {"products": len(rows),
            "nutriscore": order(["a", "b", "c", "d", "e", "unknown"], ns),
            "nova": order(["1", "2", "3", "4", "unknown"], nova),
            "greenscore": order(["a+", "a", "b", "c", "d", "e", "f", "unknown"], gs),
            "allergens": {"with_info": n_info,
                          "list": [{"k": a, "contains": contains.get(a, 0), "traces": traces.get(a, 0)}
                                   for a in EU14 if contains.get(a) or traces.get(a)]}}


def recall_allergens(q, rid, info):
    """For an undeclared-allergen recall: sister products of the same plant that DO contain that allergen."""
    found = allergens_in_notice(info.get("reason"), info.get("title"))
    if not found:
        return None
    rows = q("""
MATCH (r:Recall {id: $id})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(p:Product)
WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(p) } AND p.has_allergen_info
  AND any(a IN $found WHERE a IN p.allergens OR a IN p.traces)
OPTIONAL MATCH (p)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
WITH pl, p, collect(DISTINCT f.name) AS brands
RETURN pl.code AS plant, p.code AS code, p.name AS name, p.image AS image, brands,
       [a IN $found WHERE a IN p.allergens] AS contains, [a IN $found WHERE a IN p.traces] AS traces
ORDER BY size(contains) DESC, CASE WHEN p.image = '' THEN 1 ELSE 0 END LIMIT 60""", {"id": rid, "found": found})
    n_info = q("""
MATCH (r:Recall {id: $id})-[:AT_PLANT]->(:Plant)<-[:MADE_AT]-(p:Product)
WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(p) } AND p.has_allergen_info
RETURN count(DISTINCT p) AS n""", {"id": rid})
    return {"allergens": found, "sisters_with_info": n_info[0]["n"] if n_info else 0,
            "sisters_handling": len({r["code"] for r in rows}), "products": rows[:24]}


def shared_allergens(q, plant, code, prod):
    """Allergens handled elsewhere in the same plant (other products' recipes or 'may contain'),
    and which of them this pack mentions neither as ingredient nor as a trace."""
    rows = q("""
MATCH (pl:Plant {code: $plant})<-[:MADE_AT]-(p:Product)
WHERE p.code <> $code AND p.has_allergen_info
RETURN p.code AS code, p.name AS name, p.allergens AS al, p.traces AS tr""", {"plant": plant, "code": code})
    contains = collections.defaultdict(list)
    for r in rows:
        for a in set(r["al"] or []) | set(r["tr"] or []):
            contains[a].append(r["name"])
    mine = set(prod.get("allergens") or []) | set(prod.get("traces") or [])
    out = [{"k": a, "products": len(contains[a]), "examples": contains[a][:3], "on_pack": a in mine}
           for a in EU14 if contains.get(a)]
    return {"others_with_info": len(rows), "product_has_info": bool(prod.get("has_allergen_info")), "list": out}


@app.get("/api/allergens/backtest")
def allergen_backtest():
    """RappelConso 'undeclared allergen' notices tied to a plant: did ANOTHER product of that plant already list the
    allergen in Open Food Facts? Compared with the same check on a random plant. OFF data is today's snapshot."""
    def go():
        q = Q()
        rows = q("""
MATCH (pl:Plant)<-[:MADE_AT]-(p:Product) WHERE p.has_allergen_info
OPTIONAL MATCH (r:Recall)-[:RECALLS]->(p)
RETURN pl.code AS plant, p.allergens AS al, p.traces AS tr, collect(r.id) AS recalls""")
        by = collections.defaultdict(list)
        for r in rows:
            by[r["plant"]].append(r)
        handled_all = {k: set().union(*[set(x["al"] or []) | set(x["tr"] or []) for x in v]) for k, v in by.items()}
        recs = q("""
MATCH (r:Recall)-[:AT_PLANT]->(pl:Plant)
RETURN r.id AS id, r.date AS date, r.reason AS reason, r.title AS title, r.url AS url, pl.code AS plant""")
        seen, tested, hits, base, per = set(), 0, 0, 0.0, collections.Counter()
        per_hit, examples = collections.Counter(), []
        n_pl = len(handled_all) or 1
        for r in recs:
            found = allergens_in_notice(r["reason"], r["title"])
            if not found or r["plant"] not in by or (r["id"], r["plant"]) in seen:
                continue
            others = [x for x in by[r["plant"]] if r["id"] not in (x["recalls"] or [])]
            if not others:
                continue
            seen.add((r["id"], r["plant"]))
            handled = set().union(*[set(x["al"] or []) | set(x["tr"] or []) for x in others])
            hit = bool(handled & set(found))
            tested += 1; hits += hit
            base += sum(1 for v in handled_all.values() if v & set(found)) / n_pl
            for a in found:
                per[a] += 1; per_hit[a] += hit
            if hit and len(examples) < 8:
                examples.append({"id": r["id"], "date": r["date"], "plant": r["plant"], "allergens": sorted(handled & set(found)),
                                 "reason": (r["reason"] or "")[:160], "url": r["url"]})
        return reply(q, tested=tested, hits=hits, share=round(hits / tested, 3) if tested else None,
                     baseline=round(base / tested, 3) if tested else None,
                     by_allergen=[{"k": a, "tested": per[a], "hits": per_hit[a]} for a, _ in per.most_common()],
                     examples=examples, plants_with_info=len(handled_all))
    return cached(("allergen_backtest",), go)


@app.get("/api/plant/{code}")
def plant(code: str):
    code = code.strip().upper()

    def go():
        q = Q()
        p = {"code": code}
        info = q("""
MATCH (pl:Plant {code: $code})
RETURN pl.code AS code, pl.country AS country, pl.kind AS kind, pl.n_products AS products,
       pl.n_brands AS brands, pl.n_families AS families, pl.n_countries AS countries, pl.n_recalls AS recalls""", p)
        if not info:
            raise HTTPException(404, "plant not found")
        fams = q("""
MATCH (pl:Plant {code: $code})<-[:MADE_AT]-(p:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
RETURN f.key AS key, f.name AS name, count(DISTINCT p) AS products
ORDER BY products DESC LIMIT 30""", p)
        links = q("""
MATCH (pl:Plant {code: $code})<-[:MADE_AT]-(p:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily),
      (p)-[:SOLD_IN]->(c:Country)
RETURN f.key AS family, c.code AS country, c.name AS country_name, count(DISTINCT p) AS products""", p)
        prods = q("""
MATCH (pl:Plant {code: $code})<-[:MADE_AT]-(p:Product)
OPTIONAL MATCH (p)-[:HAS_BRAND]->(b:Brand)
OPTIONAL MATCH (p)-[:SOLD_IN]->(c:Country)
WITH p, collect(DISTINCT b.name) AS brands, collect(DISTINCT c.name) AS countries
RETURN p.code AS code, p.name AS name, p.image AS image, p.nutriscore AS nutriscore, p.nova AS nova,
       p.greenscore AS greenscore, brands, countries
ORDER BY CASE WHEN p.image = '' THEN 1 ELSE 0 END, size(countries) DESC, size(brands) DESC LIMIT 80""", p)
        recalls = q("""
MATCH (r:Recall)-[:AT_PLANT]->(pl:Plant {code: $code})
RETURN r.id AS id, r.date AS date, r.title AS title, r.reason AS reason, r.url AS url, r.image AS image,
       'health mark' AS via
UNION
MATCH (r:Recall)-[:RECALLS]->(:Product)-[:MADE_AT]->(pl:Plant {code: $code})
RETURN r.id AS id, r.date AS date, r.title AS title, r.reason AS reason, r.url AS url, r.image AS image,
       'barcode' AS via""", p)
        seen, recs = set(), []
        for r in sorted(recalls, key=lambda r: r["date"] or "", reverse=True):
            if r["id"] not in seen:
                seen.add(r["id"]); recs.append(r)
        return reply(q, plant=info[0], families=fams, links=links, products=prods, recalls=recs[:30],
                     scores=plant_scores(q, code))
    return cached(("plant", code), go)


@app.get("/api/recalls/top")
def recalls_top(limit: int = 40):
    limit = max(5, min(limit, 100))

    def go():
        q = Q()
        rows = q("""
MATCH (r:Recall)-[:AT_PLANT]->(pl:Plant)
WHERE r.n_siblings > 0
WITH r, collect(pl.code) AS plants
RETURN r.id AS id, r.date AS date, r.title AS title, r.reason AS reason, r.image AS image,
       r.n_siblings AS siblings, r.n_sibling_families AS families, r.n_sibling_countries AS countries, plants
ORDER BY siblings DESC, countries DESC LIMIT $limit""", {"limit": limit})
        feat = q("""
MATCH (r:Recall)-[:AT_PLANT]->(pl:Plant)
WHERE r.id IN $ids
WITH r, collect(pl.code) AS plants
RETURN r.id AS id, r.date AS date, r.title AS title, r.reason AS reason, r.image AS image,
       r.n_siblings AS siblings, r.n_sibling_families AS families, r.n_sibling_countries AS countries, plants""",
                 {"ids": FEATURED_RECALLS})
        for f in feat:
            f["featured"] = True
        ids = {f["id"] for f in feat}
        rows = feat + [r for r in rows if r["id"] not in ids]
        return reply(q, recalls=rows)
    return cached(("rtop", limit), go)


@app.get("/api/recall/{rid}")
def recall(rid: str, asof: str = "", country: str = ""):
    """asof (YYYY-MM-DD): only notices published on or before that day count. country: only sister products sold there."""
    asof = asof if re.match(r"^\d{4}-\d{2}-\d{2}$", asof or "") else ""
    country = (country or "").strip()[:60]
    def go():
        q = Q()
        p = {"id": rid}
        f = {"id": rid, "asof": asof or None, "country": country or None}
        info = q("""
MATCH (r:Recall {id: $id})
RETURN r.id AS id, r.date AS date, r.title AS title, r.reason AS reason, r.risk AS risk, r.url AS url,
       r.image AS image, r.brand AS brand, r.category AS category, r.health_mark AS health_mark,
       r.distributors AS distributors""", p)
        if not info:
            raise HTTPException(404, "recall not found")
        recalled = q("""
MATCH (r:Recall {id: $id})-[:RECALLS]->(p:Product)
OPTIONAL MATCH (p)-[:HAS_BRAND]->(b:Brand)
OPTIONAL MATCH (p)-[:SOLD_IN]->(c:Country)
RETURN p.code AS code, p.name AS name, p.image AS image, p.nutriscore AS nutriscore, p.nova AS nova, p.greenscore AS greenscore, p.allergens AS allergens,
       collect(DISTINCT b.name) AS brands, collect(DISTINCT c.name) AS countries""", p)
        plants = q("""
MATCH (r:Recall {id: $id})-[:AT_PLANT]->(pl:Plant)
RETURN pl.code AS code, pl.country AS country, pl.n_products AS products, pl.n_families AS families,
       pl.n_countries AS countries, pl.n_recalls AS recalls""", p)
        # Totals over ALL sister products (the list below is capped), split by the date of their own notices:
        # "before" = already had a notice of its own on or before this recall's date; "later" = only after it.
        totals = q("""
MATCH (r:Recall {id: $id})-[:AT_PLANT]->(:Plant)<-[:MADE_AT]-(other:Product)
WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(other) }
  AND ($country IS NULL OR EXISTS { MATCH (other)-[:SOLD_IN]->(c:Country) WHERE c.name = $country OR c.code = $country })
WITH DISTINCT r, other
OPTIONAL MATCH (other)<-[:RECALLS]-(r2:Recall)
WHERE r2.id <> r.id AND ($asof IS NULL OR r2.date <= $asof)
WITH r, other, collect(r2.date) AS ds
RETURN count(other) AS total,
       sum(CASE WHEN size(ds) > 0 THEN 1 ELSE 0 END) AS with_own,
       sum(CASE WHEN any(x IN ds WHERE x <= r.date) THEN 1 ELSE 0 END) AS before,
       sum(CASE WHEN size(ds) > 0 AND all(x IN ds WHERE x > r.date) THEN 1 ELSE 0 END) AS later""", f)
        t0 = totals[0] if totals else {"total": 0, "with_own": 0, "before": 0, "later": 0}
        t0["to_check"] = t0["total"] - t0["with_own"]
        siblings = q("""
MATCH (r:Recall {id: $id})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(other:Product)
WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(other) }
  AND ($country IS NULL OR EXISTS { MATCH (other)-[:SOLD_IN]->(c:Country) WHERE c.name = $country OR c.code = $country })
OPTIONAL MATCH (other)<-[:RECALLS]-(r2:Recall)
WHERE $asof IS NULL OR r2.date <= $asof
WITH r, pl, other, collect(DISTINCT r2.id) AS own_recalls, collect(DISTINCT r2.url) AS own_urls,
     collect(DISTINCT CASE WHEN r2 IS NULL THEN NULL ELSE {id: r2.id, date: r2.date, url: r2.url} END) AS own
OPTIONAL MATCH (other)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
WITH r, pl, other, own_recalls, own_urls, own, collect(DISTINCT f.name) AS brands
OPTIONAL MATCH (other)-[:SOLD_IN]->(c:Country)
WITH r, pl, other, own_recalls, own_urls, own, brands, collect(DISTINCT c.name) AS sold_in
RETURN pl.code AS plant, other.code AS code, other.name AS name, other.image AS image, brands, sold_in,
       other.nutriscore AS nutriscore, other.nova AS nova, other.greenscore AS greenscore,
       own_recalls, own_urls, own,
       CASE WHEN size([x IN own WHERE x.date <= r.date]) > 0 THEN 'before'
            WHEN size(own) > 0 THEN 'later' ELSE 'check' END AS status
ORDER BY size(own_recalls) DESC, size(sold_in) DESC, CASE WHEN other.image = '' THEN 1 ELSE 0 END LIMIT 200""", f)
        others = q("""
MATCH (r:Recall {id: $id})-[:AT_PLANT]->(pl:Plant)<-[:AT_PLANT]-(r2:Recall)
WHERE r2.id <> $id
RETURN DISTINCT r2.id AS id, r2.date AS date, r2.title AS title, r2.brand AS brand, r2.url AS url
ORDER BY date DESC LIMIT 40""", p)
        allergen_ctx = recall_allergens(q, rid, info[0])
        return reply(q, recall=info[0], recalled=recalled, plants=plants, siblings=siblings, sibling_totals=t0, other_notices=others,
                     allergen_context=allergen_ctx,
                     cascade=_episode_for(rid), filters={"asof": asof, "country": country})
    return cached(("recall", rid, asof, country), go)


_DETAILS = None


def recall_details():
    """Lot lines, sale period and printed health mark of each notice (data/recall_details.json, from RappelConso)."""
    global _DETAILS
    if _DETAILS is None:
        f = os.path.join(HERE, "data", "recall_details.json")
        _DETAILS = json.load(open(f)) if os.path.exists(f) else {}
    return _DETAILS


@app.get("/api/why/{rid}/{code}")
def why(rid: str, code: str):
    """Why is this product on the check list of this recall? The graph path, then its own notices, kept apart."""
    def go():
        q = Q()
        p = {"id": rid, "code": code}
        path = q("""
MATCH (r:Recall {id: $id})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(o:Product {code: $code})
OPTIONAL MATCH (o)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
OPTIONAL MATCH (o)-[:SOLD_IN]->(c:Country)
RETURN r.id AS recall, r.date AS date, r.title AS title, r.brand AS recall_brand, r.health_mark AS printed_mark,
       r.url AS url, pl.code AS plant, pl.country AS plant_country, pl.n_products AS plant_products,
       o.code AS code, o.name AS name, o.image AS image, o.nutriscore AS nutriscore, o.nova AS nova,
       o.greenscore AS greenscore, o.allergens AS allergens, o.traces AS traces, o.has_allergen_info AS has_allergen_info,
       collect(DISTINCT f.name) AS brands, collect(DISTINCT c.name) AS sold_in""", p)
        if not path:
            raise HTTPException(404, "no path from this recall to this product")
        d0 = path[0]
        own = q("""
MATCH (o:Product {code: $code})<-[:RECALLS]-(r2:Recall)
WHERE r2.id <> $id
RETURN r2.id AS id, r2.date AS date, r2.title AS title, r2.reason AS reason, r2.brand AS brand, r2.url AS url
ORDER BY date""", p)
        D = recall_details()
        d_ref = datetime.date.fromisoformat(str(d0["date"])[:10])
        for n in own:
            det = D.get(str(n["id"]), {})
            n["lots"] = [l for l in det.get("lots", []) if l.get("gtin") == code][:12]
            n["sale_from"], n["sale_to"], n["fiche"] = det.get("sale_from", ""), det.get("sale_to", ""), det.get("fiche", "")
            n["days_after"] = (datetime.date.fromisoformat(str(n["date"])[:10]) - d_ref).days
            n["when"] = "before" if n["days_after"] <= 0 else "later"
        det0 = D.get(str(rid), {})
        return reply(q, path=d0, own_notices=own, plant_allergens=shared_allergens(q, d0["plant"], code, d0),
                     recall_notice={"fiche": det0.get("fiche", ""), "health_mark": det0.get("health_mark", ""),
                                    "sale_from": det0.get("sale_from", ""), "sale_to": det0.get("sale_to", ""),
                                    "lots": det0.get("lots", [])[:12]})
    return cached(("why", rid, code), go)


@app.get("/api/search")
def search(q: str = ""):
    term = q.strip()
    if len(term) < 2:
        return JSONResponse({"data": {"plants": [], "brands": [], "products": []}, "queries": []})

    def go():
        qq = Q()
        codes = [k for k, _, _ in normalize_plant_code(term)]
        prefix = codes[0] if codes else re.sub(r"[\s.\-_/]+", "-", term).strip("-").upper()
        plants = []
        if re.search(r"\d", term):
            plants = qq("""
MATCH (pl:Plant)
WHERE pl.code STARTS WITH $prefix
RETURN pl.code AS plant, pl.country AS country, pl.kind AS kind, pl.n_products AS products,
       pl.n_families AS families, pl.n_countries AS countries
ORDER BY products DESC LIMIT 15""", {"prefix": prefix})
        brands = qq("""
MATCH (f:BrandFamily)
WHERE f.key CONTAINS $key
WITH f LIMIT 8
MATCH (f)<-[:IN_FAMILY]-(:Brand)<-[:HAS_BRAND]-(p:Product)-[:MADE_AT]->(pl:Plant)
RETURN f.name AS family, pl.code AS plant, pl.country AS country, pl.n_families AS plant_families,
       count(DISTINCT p) AS products
ORDER BY products DESC LIMIT 20""", {"key": slug(term)}) if slug(term) else []
        products = []
        ft = re.sub(r"[^\w\s]", " ", term).strip()
        if ft:
            try:
                products = qq("""
CALL db.index.fulltext.queryNodes('product_text', $text) YIELD node, score
WITH node AS p, score ORDER BY score DESC LIMIT 20
MATCH (p)-[:MADE_AT]->(pl:Plant)
OPTIONAL MATCH (p)-[:HAS_BRAND]->(b:Brand)
RETURN p.code AS code, p.name AS name, p.image AS image, pl.code AS plant, collect(DISTINCT b.name) AS brands,
       p.nutriscore AS nutriscore, p.nova AS nova, p.greenscore AS greenscore, score
ORDER BY score DESC""", {"text": ft})
            except Exception:
                products = []
        return reply(qq, plants=plants, brands=brands, products=products)
    return cached(("search", term.lower()), go)


# ---------------------------------------------------------------- cascades (parcours 4)
def _d(s):
    return datetime.date.fromisoformat(str(s)[:10])


def _brand_families(brand):
    out = []
    for b in re.split(r"[,;/¤]|\bet\b", brand or ""):
        b = b.strip()
        k = slug(b)
        if not k or k in ("sans-marque", "non", "aucune", "na"):
            continue
        fk = family_of(k)
        if fk not in [x[0] for x in out]:
            out.append((fk, b))
    return out


def _all_episodes():
    def go():
        q = Q()
        rows = q("""
MATCH (r:Recall)-[:AT_PLANT]->(pl:Plant)
RETURN pl.code AS plant, r.id AS id, r.date AS date, r.brand AS brand
ORDER BY plant, date""")
        by = collections.defaultdict(list)
        for r in rows:
            if r["date"]:
                by[r["plant"]].append(r)
        eps = []

        def make(plant, cur):
            fams = {}
            for r in cur:
                for k, name in _brand_families(r["brand"]):
                    fams.setdefault(k, name)
            # collapse brand variants (le-gaulois-pro -> le-gaulois) so the ranking counts real brands
            fams = {k: v for k, v in fams.items() if not any(k != o and k.startswith(o + "-") for o in fams)}
            return {"plant": plant, "start": str(cur[0]["date"])[:10], "end": str(cur[-1]["date"])[:10],
                    "days": (_d(cur[-1]["date"]) - _d(cur[0]["date"])).days, "notices": len(cur),
                    "brands": len(fams), "sample_brands": list(fams.values())[:8], "ids": [r["id"] for r in cur]}
        for plant, rs in by.items():
            rs.sort(key=lambda r: str(r["date"]))
            cur = [rs[0]]
            for r in rs[1:]:
                if (_d(r["date"]) - _d(cur[-1]["date"])).days <= 14:
                    cur.append(r)
                else:
                    eps.append(make(plant, cur)); cur = [r]
            eps.append(make(plant, cur))
        eps = [e for e in eps if e["notices"] >= 2 and e["brands"] >= 2]
        eps.sort(key=lambda e: (-e["brands"], -e["notices"], e["start"]))
        return q, eps
    return cached("episodes", go)


def _episode_for(rid):
    for e in _all_episodes()[1]:
        if rid in e["ids"]:
            return {"plant": e["plant"], "start": e["start"], "notices": e["notices"], "brands": e["brands"]}
    return None


@app.get("/api/cascades/top")
def cascades_top(limit: int = 30):
    q, eps = _all_episodes()
    return JSONResponse({"data": {"cascades": [{k: v for k, v in e.items() if k != "ids"} for e in eps[:limit]]},
                         "queries": q.log})


@app.get("/api/cascade/{code}")
def cascade(code: str, start: str = ""):
    code = code.strip().upper()

    def go():
        q = Q()
        p = {"code": code}
        info = q("""
MATCH (pl:Plant {code: $code})
RETURN pl.code AS code, pl.country AS country, pl.kind AS kind, pl.n_products AS products,
       pl.n_brands AS brands, pl.n_families AS families, pl.n_countries AS countries, pl.n_recalls AS recalls""", p)
        if not info:
            raise HTTPException(404, "plant not found")
        st = start or next((e["start"] for e in _all_episodes()[1] if e["plant"] == code), "1900-01-01")
        recs = q("""
MATCH (r:Recall)-[:AT_PLANT]->(pl:Plant {code: $code})
WHERE r.date >= $start
RETURN r.id AS id, r.date AS date, r.title AS title, r.brand AS brand, r.reason AS reason, r.url AS url,
       r.image AS image
ORDER BY date""", {"code": code, "start": st})
        episode = []
        for r in recs:
            if episode and (_d(r["date"]) - _d(episode[-1]["date"])).days > 14:
                break
            episode.append(r)
        fams = q("""
MATCH (pl:Plant {code: $code})<-[:MADE_AT]-(p:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
RETURN f.key AS key, f.name AS name, count(DISTINCT p) AS products
ORDER BY products DESC""", p)
        links = q("""
MATCH (pl:Plant {code: $code})<-[:MADE_AT]-(p:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily),
      (p)-[:SOLD_IN]->(c:Country)
RETURN f.key AS family, c.name AS country, count(DISTINCT p) AS products""", p)
        prods = q("""
MATCH (r:Recall)-[:RECALLS]->(p:Product)
WHERE r.id IN $ids
RETURN r.id AS recall, p.code AS code, p.name AS name, p.image AS image""", {"ids": [r["id"] for r in episode]})
        known = {f["key"]: f["name"] for f in fams}

        def match(k):
            # loose match of a RappelConso brand to the plant's OFF brand families (paturage ~ paturages)
            if k in known:
                return k
            for kk in known:
                if len(k) >= 4 and len(kk) >= 4 and (kk.rstrip("s") == k.rstrip("s") or kk.startswith(k + "-")
                                                     or k.startswith(kk + "-") or kk.replace("-", "") == k.replace("-", "")):
                    return kk
            return None
        d0 = _d(episode[0]["date"]) if episode else None
        timeline = []
        for r in episode:
            fl = []
            for k, name in _brand_families(r["brand"]):
                m = match(k)
                fl.append({"key": m or k, "name": known[m] if m else name.title(), "in_graph": bool(m)})
            timeline.append({**r, "day": (_d(r["date"]) - d0).days, "families": fl,
                             "products": [x for x in prods if x["recall"] == r["id"]]})
        return reply(q, plant=info[0], start=st, families=fams, links=links, timeline=timeline)
    return cached(("cascade", code, start), go)
from agent_api import router as agent_router; app.include_router(agent_router)  # recall agent (Claude Code + Relate MCP)
