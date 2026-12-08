"""Same Plant MVP: FastAPI over an embedded Relate graph store.

Run: RELATE_TELEMETRY=0 uvicorn app:app --host 127.0.0.1 --port 8000 (or ./run.sh)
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
STORE = os.path.join(HERE, "store", "sameplant.rl")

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
RETURN p.code AS code, p.name AS name, p.image AS image, p.nutriscore AS nutriscore, brands, countries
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
        return reply(q, plant=info[0], families=fams, links=links, products=prods, recalls=recs[:30])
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
def recall(rid: str):
    def go():
        q = Q()
        p = {"id": rid}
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
RETURN p.code AS code, p.name AS name, p.image AS image, collect(DISTINCT b.name) AS brands,
       collect(DISTINCT c.name) AS countries""", p)
        plants = q("""
MATCH (r:Recall {id: $id})-[:AT_PLANT]->(pl:Plant)
RETURN pl.code AS code, pl.country AS country, pl.n_products AS products, pl.n_families AS families,
       pl.n_countries AS countries, pl.n_recalls AS recalls""", p)
        siblings = q("""
MATCH (r:Recall {id: $id})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(other:Product)
WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(other) }
OPTIONAL MATCH (other)<-[:RECALLS]-(r2:Recall)
WITH pl, other, collect(DISTINCT r2.id) AS own_recalls, collect(DISTINCT r2.url) AS own_urls
OPTIONAL MATCH (other)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
WITH pl, other, own_recalls, own_urls, collect(DISTINCT f.name) AS brands
OPTIONAL MATCH (other)-[:SOLD_IN]->(c:Country)
WITH pl, other, own_recalls, own_urls, brands, collect(DISTINCT c.name) AS sold_in
RETURN pl.code AS plant, other.code AS code, other.name AS name, other.image AS image, brands, sold_in,
       own_recalls, own_urls
ORDER BY size(own_recalls) DESC, size(sold_in) DESC, CASE WHEN other.image = '' THEN 1 ELSE 0 END LIMIT 200""", p)
        others = q("""
MATCH (r:Recall {id: $id})-[:AT_PLANT]->(pl:Plant)<-[:AT_PLANT]-(r2:Recall)
WHERE r2.id <> $id
RETURN DISTINCT r2.id AS id, r2.date AS date, r2.title AS title, r2.brand AS brand, r2.url AS url
ORDER BY date DESC LIMIT 40""", p)
        return reply(q, recall=info[0], recalled=recalled, plants=plants, siblings=siblings, other_notices=others,
                     cascade=_episode_for(rid))
    return cached(("recall", rid), go)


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
       score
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
