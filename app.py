"""Whopakit MVP: FastAPI over an embedded Relate graph store.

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

app = FastAPI(title="Whopakit")
os.makedirs(os.path.join(HERE, "static"), exist_ok=True)
app.mount("/static", StaticFiles(directory=os.path.join(HERE, "static")), name="static")
FEATURED_RECALLS = ["17265"]  # Petit Prix Morbier AOP, plant FR-25-155-001 (demo case)
_lock = threading.Lock()
# Relate connections are thread-affine: one dedicated thread owns the connection, every query goes through it.
_exec = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="relate")
_db = _exec.submit(relate.connect, STORE).result()
_cache = {}


@app.middleware("http")
async def no_cache_on_errors(request, call_next):
    """A CDN in front (Vercel) must never keep an error: 4xx/5xx answers say no-store."""
    resp = await call_next(request)
    if request.url.path == "/static/sw.js":
        resp.headers["Service-Worker-Allowed"] = "/"   # the worker lives in /static but controls the whole app
    if resp.status_code >= 400:
        resp.headers["Cache-Control"] = "no-store"
        resp.headers["CDN-Cache-Control"] = "no-store"
    return resp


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


_PLANT_META = None


def plants_fr():
    """Official name and town of approved plants, from national lists: data/plants_fr.json (French Ministry of
    Agriculture, DGAL) and data/plants_eu.json (other countries). Names of individual farms are left out on purpose
    (only the town is kept)."""
    global _PLANT_META
    if _PLANT_META is None:
        meta = {}
        for fn in ("plants_eu.json", "plants_fr.json"):
            f = os.path.join(HERE, "data", fn)
            if os.path.exists(f):
                try:
                    meta.update(json.load(open(f)).get("plants", {}))
                except Exception as e:
                    print("plant names not loaded:", fn, e)
        _PLANT_META = meta
    return _PLANT_META


def _with_plant_names(x):
    """Walk an answer: plant dicts (code = a plant key) get name/town, rows pointing at a plant get plant_name/plant_town."""
    if isinstance(x, list):
        for v in x:
            _with_plant_names(v)
    elif isinstance(x, dict):
        meta = plants_fr()
        c = x.get("code")
        if isinstance(c, str) and "name" not in x and "-" in c and c in meta:
            m = meta[c]
            x["name"], x["town"] = m.get("name"), m.get("town")
        pc = x.get("plant")
        if isinstance(pc, str) and "plant_name" not in x and pc in meta:
            m = meta[pc]
            x["plant_name"], x["plant_town"] = m.get("name"), m.get("town")
        for v in x.values():
            if isinstance(v, (list, dict)):
                _with_plant_names(v)
    return x


def reply(q, **data):
    return JSONResponse({"data": _with_plant_names(data), "queries": q.log})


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
        n_info = {k: len(v) for k, v in by.items()}
        base_size, n_size = 0.0, 0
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
            # fairer baseline: plants with about as many products with allergen data (bigger plants handle more allergens)
            n = len(others)
            peers = [k for k in by if k != r["plant"] and max(1, n * 0.7) <= n_info[k] <= max(n * 1.3, n + 1)]
            if peers:
                base_size += sum(1 for k in peers if handled_all[k] & set(found)) / len(peers); n_size += 1
            for a in found:
                per[a] += 1; per_hit[a] += hit
            if hit and len(examples) < 8:
                examples.append({"id": r["id"], "date": r["date"], "plant": r["plant"], "allergens": sorted(handled & set(found)),
                                 "reason": (r["reason"] or "")[:160], "url": r["url"]})
        return reply(q, tested=tested, hits=hits, share=round(hits / tested, 3) if tested else None,
                     baseline=round(base / tested, 3) if tested else None,
                     baseline_same_size=round(base_size / n_size, 3) if n_size else None,
                     by_allergen=[{"k": a, "tested": per[a], "hits": per_hit[a]} for a, _ in per.most_common()],
                     examples=examples, plants_with_info=len(handled_all))
    return cached(("allergen_backtest",), go)


@app.get("/api/plant/{code}")
def plant(code: str, lang: str = "en"):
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
                     scores=plant_scores(q, code), additives=_plant_additives_for(q, code, lang))
    return cached(("plant", code, lang), go)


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


# ---------------------------------------------------------------- additives and our score (additives.py, store v6+)
def _letter(score):
    if score is None:
        return None
    return "A" if score >= 80 else "B" if score >= 60 else "C" if score >= 40 else "D" if score >= 20 else "E"


def _additives_for(q, code, lang):
    """Product additives and our score, in the shape the front expects; None when the store has no additive layer."""
    try:
        import additives as ADD
        pa = ADD.product_additives(q, code, lang)
    except Exception as e:
        print("additives unavailable:", e)
        return None
    if not pa:
        return None
    sc = pa.get("score") or {}
    return {
        "additives_known": pa.get("additives_known"),
        "additives_note": pa.get("note"),
        "additives": [{"code": a["code"], "name": a.get("name"), "risk": "none" if (a.get("risk") or "").startswith("none") else a.get("risk"),
                       "classes": a.get("classes") or [], "reasons": a.get("reasons") or [],
                       "sources": [{k: s.get(k) for k in ("id", "title", "year", "url", "kind", "finding")} for s in a.get("sources") or []]}
                      for a in pa.get("additives") or []],
        "our_score": None if sc.get("value") is None else {
            "score": sc.get("value"), "letter": _letter(sc.get("value")), "band": sc.get("band"),
            "parts": sc.get("parts") or {}, "parts_known": sc.get("parts_known"), "method": sc.get("method")},
    }


def _plant_additives_for(q, plant_code, lang):
    try:
        import additives as ADD
        pa = ADD.plant_additives(q, plant_code, lang)
    except Exception as e:
        print("plant additives unavailable:", e)
        return None
    if not pa or not pa.get("with_ingredient_list"):
        return None
    cmp = pa.get("comparison") or {}
    return {"share_risky": pa.get("share_moderate_or_high"), "median_share": cmp.get("median_plant_share"),
            "comparable": cmp.get("comparable"), "percentile": cmp.get("percentile"),
            "with_ingredient_list": pa.get("with_ingredient_list"), "with_moderate_or_high": pa.get("with_moderate_or_high"),
            "score_avg": pa.get("score_avg"), "median_score_avg": cmp.get("median_plant_score_avg"),
            "top": [{"code": t["code"], "name": t.get("name"), "risk": "none" if (t.get("risk") or "").startswith("none") else t.get("risk"),
                     "products": t.get("products")} for t in pa.get("top_additives") or []][:10],
            "note": pa.get("note")}


@app.get("/api/additive/{e_code}")
def additive(e_code: str, lang: str = "en"):
    def go():
        q = Q()
        try:
            import additives as ADD
            a = ADD.additive_detail(q, e_code, lang)
        except Exception as e:
            raise HTTPException(503, f"additive layer unavailable: {e}")
        if not a:
            raise HTTPException(404, "additive not found")
        return reply(q, additive=a)
    return cached(("additive", e_code.lower(), lang), go)


# ---------------------------------------------------------------- one product (barcode scan entry point)
_GTIN_RECALLS = None


def recalls_by_gtin():
    """GTIN -> recall ids, from the lot lines of every RappelConso notice (covers products outside our graph too)."""
    global _GTIN_RECALLS
    if _GTIN_RECALLS is None:
        idx = collections.defaultdict(set)
        for rid, det in recall_details().items():
            for l in det.get("lots", []):
                g = re.sub(r"\D", "", str(l.get("gtin") or "")).lstrip("0")
                if len(g) >= 6:          # "00000000" and other placeholders in the notices are not barcodes
                    idx[g].add(str(rid))
        _GTIN_RECALLS = idx
    return _GTIN_RECALLS


def _gtin_variants(code):
    c = re.sub(r"\D", "", code or "")
    out = {c, c.lstrip("0")}
    if c:
        out |= {c.zfill(13), c.zfill(8)}
    return [x for x in out if x]


_OFF_CACHE = {}


def off_lookup(code):
    """Product outside our graph: name, image and scores from the Open Food Facts API (cached, 4 s timeout)."""
    if code in _OFF_CACHE:
        return _OFF_CACHE[code]
    import urllib.request
    res = None
    try:
        url = f"https://world.openfoodfacts.org/api/v2/product/{code}.json?fields=code,product_name,brands,image_small_url,nutriscore_grade,nova_group,environmental_score_grade,allergens_tags,traces_tags,emb_codes_tags,countries_tags"
        req = urllib.request.Request(url, headers={"User-Agent": "SamePlant/1.0 (open data hackathon project)"})
        with urllib.request.urlopen(req, timeout=4) as r:
            j = json.load(r)
        p = j.get("product") if j.get("status") == 1 else None
        if p:
            eu = ("milk", "gluten", "eggs", "soybeans", "fish", "nuts", "peanuts", "mustard", "sulphur-dioxide-and-sulphites",
                  "celery", "crustaceans", "molluscs", "sesame-seeds", "lupin")
            g = (p.get("environmental_score_grade") or "").lower()
            res = {"code": code, "name": (p.get("product_name") or "").strip() or code, "image": p.get("image_small_url") or "",
                   "brands": [b.strip() for b in (p.get("brands") or "").split(",") if b.strip()][:6],
                   "nutriscore": (p.get("nutriscore_grade") or "") if (p.get("nutriscore_grade") or "") in list("abcde") else "",
                   "nova": p.get("nova_group") if p.get("nova_group") in (1, 2, 3, 4) else None,
                   "greenscore": "a+" if g in ("a-plus", "a+") else (g if g in list("abcdef") else ""),
                   "allergens": [a for a in eu if "en:" + a in (p.get("allergens_tags") or [])],
                   "traces": [a for a in eu if "en:" + a in (p.get("traces_tags") or [])],
                   "emb_codes": p.get("emb_codes_tags") or [], "source": "openfoodfacts-live"}
    except Exception:
        res = None
    _OFF_CACHE[code] = res
    return res


@app.get("/api/product/{code}")
def product(code: str, lang: str = "en"):
    """Everything about one barcode: the product, its plant(s), its own recalls (by barcode in the notices' lot lines),
    the plant's other recalls, its sister products, scores, shared-plant allergens. Products outside the graph
    (no health mark in Open Food Facts) still get their recalls and a live Open Food Facts card."""
    code = re.sub(r"\D", "", code or "")[:14]
    if len(code.lstrip("0")) < 6:
        raise HTTPException(400, "barcode expected")

    def go():
        q = Q()
        variants = _gtin_variants(code)
        rows = q("""
MATCH (p:Product) WHERE p.code IN $codes
OPTIONAL MATCH (p)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
OPTIONAL MATCH (p)-[:SOLD_IN]->(c:Country)
RETURN p.code AS code, p.name AS name, p.image AS image, p.category AS category, p.nutriscore AS nutriscore,
       p.nova AS nova, p.greenscore AS greenscore, p.allergens AS allergens, p.traces AS traces,
       p.has_allergen_info AS has_allergen_info, collect(DISTINCT f.name) AS brands, collect(DISTINCT c.name) AS countries
LIMIT 1""", {"codes": variants})
        prod = rows[0] if rows else None
        # own recalls: graph edges + barcode found in the lot lines of any notice
        rids = set()
        idx = recalls_by_gtin()
        for v in variants:
            rids |= idx.get(v.lstrip("0"), set())
        if prod:
            rids |= {r["id"] for r in q("MATCH (r:Recall)-[:RECALLS]->(p:Product {code: $code}) RETURN r.id AS id", {"code": prod["code"]})}
        own = q("""
MATCH (r:Recall) WHERE r.id IN $ids
RETURN r.id AS id, r.date AS date, r.title AS title, r.reason AS reason, r.risk AS risk, r.url AS url, r.image AS image,
       r.brand AS brand ORDER BY date DESC""", {"ids": sorted(rids)}) if rids else []
        D = recall_details()
        for n in own:
            det = D.get(str(n["id"]), {})
            n["lots"] = [l for l in det.get("lots", []) if re.sub(r"\D", "", str(l.get("gtin") or "")).lstrip("0") in {v.lstrip("0") for v in variants}][:8]
            n["sale_from"], n["sale_to"] = det.get("sale_from", ""), det.get("sale_to", "")
        if not prod:
            live = off_lookup(code)
            return reply(q, product=live, in_graph=False, plants=[], own_recalls=own, plant_recalls=[], sisters=[],
                         sister_total=0, scores=None, plant_allergens=None)
        plants = q("""
MATCH (p:Product {code: $code})-[:MADE_AT]->(pl:Plant)
RETURN pl.code AS code, pl.country AS country, pl.kind AS kind, pl.n_products AS products, pl.n_families AS families,
       pl.n_countries AS countries, pl.n_recalls AS recalls
ORDER BY CASE WHEN pl.kind = 'approved' THEN 0 ELSE 1 END, products DESC""", {"code": prod["code"]})
        main = plants[0]["code"] if plants else None
        prec = q("""
MATCH (p:Product {code: $code})-[:MADE_AT]->(pl:Plant)<-[:AT_PLANT]-(r:Recall)
WHERE NOT r.id IN $own
RETURN DISTINCT r.id AS id, r.date AS date, r.title AS title, r.reason AS reason, r.url AS url, r.brand AS brand, pl.code AS plant
ORDER BY date DESC LIMIT 12""", {"code": prod["code"], "own": sorted(rids)}) if plants else []
        sis = q("""
MATCH (p:Product {code: $code})-[:MADE_AT]->(pl:Plant)<-[:MADE_AT]-(o:Product)
WHERE o.code <> $code
WITH DISTINCT o, pl
OPTIONAL MATCH (o)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
OPTIONAL MATCH (o)<-[:RECALLS]-(r:Recall)
WITH o, pl, collect(DISTINCT f.name) AS brands, count(DISTINCT r) AS recalls
RETURN o.code AS code, o.name AS name, o.image AS image, o.nutriscore AS nutriscore, o.nova AS nova,
       o.greenscore AS greenscore, brands, recalls, pl.code AS plant
ORDER BY recalls DESC, CASE WHEN o.image = '' THEN 1 ELSE 0 END, size(brands) DESC LIMIT 24""", {"code": prod["code"]}) if plants else []
        tot = q("""
MATCH (p:Product {code: $code})-[:MADE_AT]->(:Plant)<-[:MADE_AT]-(o:Product) WHERE o.code <> $code
RETURN count(DISTINCT o) AS n""", {"code": prod["code"]}) if plants else [{"n": 0}]
        add = _additives_for(q, prod["code"], lang)
        if add:
            prod.update({k: add[k] for k in ("additives_known", "additives_note", "additives", "our_score")})
        return reply(q, product=prod, in_graph=True, plants=plants, own_recalls=own, plant_recalls=prec, sisters=sis,
                     plant_additives=_plant_additives_for(q, main, lang) if main else None,
                     sister_total=tot[0]["n"] if tot else 0,
                     scores=plant_scores(q, main) if main else None,
                     plant_allergens=shared_allergens(q, main, prod["code"], prod) if main else None)
    return cached(("product", code, lang), go)


# ---------------------------------------------------------------- my assortment (quality teams)
from pydantic import BaseModel


class Assortment(BaseModel):
    barcodes: list[str]
    recall_id: str | None = None


@app.post("/api/assortment")
def assortment(body: Assortment):
    """A quality team's list of barcodes, checked against the graph: own recall notices (by barcode in the lot lines),
    plants, and, for a given recall, which of these products come from the same plant. No AI: plain Cypher."""
    codes = []
    for c in body.barcodes[:500]:
        c = re.sub(r"\D", "", str(c or ""))[:14]
        if len(c.lstrip("0")) >= 6 and c not in codes:
            codes.append(c)
    if not codes:
        raise HTTPException(400, "barcodes expected")
    rid = re.sub(r"[^0-9A-Za-z_-]", "", body.recall_id or "")[:20] or None
    q = Q()
    variants = {c: _gtin_variants(c) for c in codes}
    allv = sorted({v for vs in variants.values() for v in vs})
    prods = q("""
MATCH (p:Product) WHERE p.code IN $codes
OPTIONAL MATCH (p)-[:MADE_AT]->(pl:Plant)
OPTIONAL MATCH (p)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
RETURN p.code AS code, p.name AS name, collect(DISTINCT pl.code) AS plants, collect(DISTINCT f.name) AS brands""",
              {"codes": allv})
    by_code = {p["code"]: p for p in prods}
    rec_plants, rec = set(), None
    if rid:
        rr = q("""
MATCH (r:Recall {id: $id}) OPTIONAL MATCH (r)-[:AT_PLANT]->(pl:Plant)
RETURN r.id AS id, r.date AS date, r.title AS title, r.url AS url, collect(pl.code) AS plants""", {"id": rid})
        if rr:
            rec = rr[0]
            rec_plants = set(rec["plants"] or [])
    idx = recalls_by_gtin()
    own_ids = {c: sorted({r for v in variants[c] for r in idx.get(v.lstrip("0"), set())}) for c in codes}
    all_ids = sorted({r for ids in own_ids.values() for r in ids})
    notices = {r["id"]: r for r in q("""
MATCH (r:Recall) WHERE r.id IN $ids RETURN r.id AS id, r.date AS date, r.title AS title, r.url AS url""", {"ids": all_ids})} if all_ids else {}
    plant_list = sorted({pl for p in prods for pl in p["plants"] or []})
    plant_recalls = collections.defaultdict(list)
    if plant_list:
        for r in q("""
MATCH (r:Recall)-[:AT_PLANT]->(pl:Plant) WHERE pl.code IN $plants
RETURN pl.code AS plant, r.id AS id, r.date AS date ORDER BY date DESC""", {"plants": plant_list}):
            plant_recalls[r["plant"]].append({"id": r["id"], "date": r["date"]})
    out, counts = [], collections.Counter()
    live_left = 25
    for c in codes:
        p = next((by_code[v] for v in variants[c] if v in by_code), None)
        if not p and live_left > 0:
            live_left -= 1
            lv = off_lookup(c)
            if lv:
                p = {"code": c, "name": lv.get("name"), "brands": lv.get("brands"), "plants": [], "_live": True}
        plants = (p or {}).get("plants") or []
        own = [notices.get(i, {"id": i}) for i in own_ids[c]]
        same = sorted(set(plants) & rec_plants) if rec_plants else []
        hist = [r for pl in plants for r in plant_recalls.get(pl, []) if not (rid and r["id"] == rid)][:5]
        if own:
            action = "recalled"          # an official notice names this barcode: check the lots
        elif same:
            action = "same_plant"        # made at the plant named by this recall: ask the supplier, check lots and dates
        elif not p or p.get("_live"):
            action = "unknown"           # not in the graph: plant unknown (no health mark in Open Food Facts)
        elif hist:
            action = "plant_history"     # the plant had other notices: worth a look
        else:
            action = "no_notice"         # no notice found in the sources used
        counts[action] += 1
        out.append({"barcode": c, "name": (p or {}).get("name"), "brands": (p or {}).get("brands") or [], "plants": plants,
                    "action": action, "own_notices": own, "same_plant_as_recall": same, "plant_notices": hist})
    order = {"recalled": 0, "same_plant": 1, "plant_history": 2, "unknown": 3, "no_notice": 4}
    out.sort(key=lambda x: order[x["action"]])
    return reply(q, recall=rec, counts=dict(counts), items=out)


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
from mcp_tools import router as mcp_tools_router; app.include_router(mcp_tools_router)  # food tools over MCP, /tools/mcp
from agent_api import router as agent_router; app.include_router(agent_router)  # recall agent (Claude Code + Relate MCP)
