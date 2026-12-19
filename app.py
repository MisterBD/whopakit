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

from build import normalize_plant_code, slug, family_of, RETAILERS, NOT_A_BRAND
import cascade_backtest

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.environ.get("SP_STORE") or os.path.join(HERE, "store", "sameplant.rl")
# side files of the store (a test server points them at the files of its own build)
META_FILE = os.environ.get("SP_BUILD_META") or os.path.join(HERE, "store", "build-meta.json")
DETAILS_FR = os.environ.get("SP_RECALL_DETAILS") or os.path.join(HERE, "data", "recall_details.json")
DETAILS_EU = os.environ.get("SP_RECALL_DETAILS_EU") or os.path.join(HERE, "data", "recall_details_eu.json")
# link types of a notice (r.link): how it reaches the graph. Notices linked by brand name or likely product only name
# no barcode and no plant: they never stand for "this product was recalled"
GRAPH_LINK = "(r.link IS NULL OR NOT r.link IN ['brand_name', 'likely_product'])"
# The status of a notice (store v11e, seventh review): '' (active), 'lifted' (lifted after a favourable re-analysis, or
# cancelled) or 'closed' (over, for instance the product expired). A lifted recall is never counted as a recall: no plant,
# brand or country count, no "recalled" marker on a product, no sister product to check, no rings, no cascade. A closed
# one counts (it took place). Lists of notices keep both, each with status, status_date, status_reason and status_url
# ('' when active), added to every notice of an answer by reply().
ACTIVE = "coalesce(r.status, '') <> 'lifted'"
ACTIVE2 = "coalesce(r2.status, '') <> 'lifted'"
STATUS_FIELDS = ("status", "status_date", "status_reason", "status_url")

app = FastAPI(title="Whopakit")
os.makedirs(os.path.join(HERE, "static"), exist_ok=True)
app.mount("/static", StaticFiles(directory=os.path.join(HERE, "static")), name="static")
FEATURED_RECALLS = ["17265"]  # Petit Prix Morbier AOP, plant FR-25-155-001 (demo case)
_lock = threading.Lock()
# Relate connections are thread-affine: one dedicated thread owns the connection, every query goes through it.
_exec = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="relate")
_db = _exec.submit(relate.connect, STORE).result()
# Answers cache: bounded and least recently used out first (a public API sees endless new keys: search terms, as_of
# dates). SP_CACHE_ENTRIES caps it (the VM sets 300: an answer of the rings weighs about 150 KiB in memory).
CACHE_ENTRIES = max(1, int(os.environ.get("SP_CACHE_ENTRIES") or 2000))
_cache = collections.OrderedDict()
_cache_lock = threading.Lock()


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
        v = v.replace("\u2014", "-").replace("\u2013", "-")  # no em or en dashes in the UI, even from data
        if "yuka" in v.lower():  # a few Open Food Facts entries are test scans named after a third-party app
            v = _TEST_SCAN.sub(" ", v).strip(" -:_")
        return v
    return v


_TEST_SCAN = re.compile(r"(?i)\b(?:test[\s_-]*yuka|yuka[\s_-]*tes?t?|yuka)\b[\s_:-]*")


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
        self.log.append({"cypher": cypher.strip(), "params": _log_params(params), "ms": ms, "rows": len(rows)})
        return rows


def _log_params(p, n=20):
    """Parameters as shown with the Cypher: long lists (e.g. $codes) cut to n items and a count. The query ran with the
    full list; the log only shows it (the page cuts it further). Without this, 84 to 97 % of a rings answer was log."""
    return {k: (v[:n] + [f"... {len(v) - n} more"] if isinstance(v, list) and len(v) > n else v)
            for k, v in (p or {}).items()}


def cached(key, fn):
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    value = fn()        # outside the lock: two threads may compute the same key once each, the answer is the same
    with _cache_lock:
        _cache[key] = value
        _cache.move_to_end(key)
        while len(_cache) > CACHE_ENTRIES:
            _cache.popitem(last=False)
    return value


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


def _with_plant_names(x, found=None):
    """Walk an answer: plant dicts (code = a plant key) get name/town, rows pointing at a plant get plant_name/plant_town.
    Plant codes met as plain strings in lists (e.g. "plants": ["FR-25-155-001"]) are collected in `found`."""
    if isinstance(x, list):
        for v in x:
            if isinstance(v, str):
                if found is not None and "-" in v and v not in found:
                    m = plants_fr().get(v)
                    if m and (m.get("name") or m.get("town")):
                        found[v] = {"name": m.get("name"), "town": m.get("town")}
            else:
                _with_plant_names(v, found)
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
                _with_plant_names(v, found)
    return x


_NOTICE_STATUS = None


def notice_status():
    """id -> (status, status_date, status_reason, status_url) of every Recall and Alert node ('' on an older store)."""
    global _NOTICE_STATUS
    if _NOTICE_STATUS is None:
        st = {}
        for label in ("Recall", "Alert"):
            rows, _ = run(f"""
MATCH (r:{label})
RETURN r.id AS id, coalesce(r.status, '') AS s, coalesce(r.status_date, '') AS d, coalesce(r.status_reason, '') AS w,
       coalesce(r.status_url, '') AS u""")
            st.update((r["id"], (r["s"], r["d"], r["w"], r["u"])) for r in rows)
        _NOTICE_STATUS = st
    return _NOTICE_STATUS


def is_lifted(rid):
    return notice_status().get(str(rid), ("",))[0] == "lifted"


def _with_status(x, st):
    """Walk an answer: every notice (a dict whose id is a Recall or Alert id) gets status, status_date, status_reason and
    status_url. A notice row that already holds a status of another meaning (the allergen overview: no_plant, listed...)
    keeps it and gets notice_status."""
    if isinstance(x, list):
        for v in x:
            if isinstance(v, (list, dict)):
                _with_status(v, st)
    elif isinstance(x, dict):
        i = x.get("id")
        if isinstance(i, str) and i in st:
            s = st[i]
            if x.get("status") not in (None, "", "lifted", "closed"):
                x.setdefault("notice_status", s[0])
            else:
                x["status"] = s[0]
            for k, v in zip(STATUS_FIELDS[1:], s[1:]):
                x.setdefault(k, v)
        for v in x.values():
            if isinstance(v, (list, dict)):
                _with_status(v, st)
    return x


def reply(q, **data):
    found = {}
    _with_status(data, notice_status())
    _with_plant_names(data, found)
    if found and "plant_names" not in data:
        data["plant_names"] = found   # official name and town of the plant codes listed as plain strings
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
            meta = json.load(open(META_FILE))
        except (OSError, ValueError):
            pass
        rc = q(f"""
MATCH (r:Recall)-[:ISSUED_IN]->(c:Country)
WHERE {ACTIVE}
RETURN c.code AS code, count(r) AS notices,
       sum(CASE WHEN {GRAPH_LINK} THEN 1 ELSE 0 END) AS linked
ORDER BY notices DESC""")
        # one total for the home page, recall_countries and /api/recalls (eighth review): counted = active + closed,
        # the Recall nodes less the lifted ones (a lifted notice stays a node, listed, never counted)
        tot = q(f"""
MATCH (r:Recall)
RETURN count(r) AS nodes, sum(CASE WHEN {ACTIVE} THEN 1 ELSE 0 END) AS counted,
       sum(CASE WHEN r.status = 'lifted' THEN 1 ELSE 0 END) AS lifted,
       sum(CASE WHEN r.status = 'closed' THEN 1 ELSE 0 END) AS closed""")
        # "EU" holds the EU-wide RASFF notifications: a source, not a country of the count
        return reply(q, counts=counts, relationships=rel[0]["rels"] if rel else 0, meta=meta, recall_countries=rc,
                     recall_countries_n=len([c for c in rc if c["code"] != "EU"]), recall_totals=tot[0] if tot else {})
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


def notice_allergens(r):
    """EU 14 keys of an undeclared-allergen notice: the build's list (recall.allergen) for every source, so that the
    notice, its sister products, the overview and the backtest name the same families (eighth review: 11915 lost its
    "produits laitiers", 7856 and 14783 counted the milk of the recipe). A French notice still needs its reason or title
    to speak of an allergen, as before; a store without the field falls back on the French keyword list."""
    al = r.get("allergen")
    if r.get("source") not in (None, "", "rappelconso"):
        return [a for a in (al or "").split(",") if a in EU14]
    if al is None:
        return allergens_in_notice(r.get("reason"), r.get("title"))
    if not re.search(r"allerg", ((r.get("reason") or "") + " " + (r.get("title") or "")).lower()):
        return []
    return [a for a in EU14 if a in al.split(",")]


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
    found = notice_allergens(info)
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
    n_handling = q("""
MATCH (r:Recall {id: $id})-[:AT_PLANT]->(:Plant)<-[:MADE_AT]-(p:Product)
WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(p) } AND p.has_allergen_info
  AND any(a IN $found WHERE a IN p.allergens OR a IN p.traces)
RETURN count(DISTINCT p) AS n,
       count(DISTINCT CASE WHEN any(a IN $found WHERE a IN p.allergens) THEN p END) AS n_contains""",
                    {"id": rid, "found": found})
    # counted apart: the list above stops at 60 rows, the counts must not
    return {"allergens": found, "sisters_with_info": n_info[0]["n"] if n_info else 0,
            "sisters_handling": n_handling[0]["n"] if n_handling else len({r["code"] for r in rows}),
            "sisters_containing": n_handling[0]["n_contains"] if n_handling else None,
            "products": rows[:24]}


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
WHERE r.source IS NULL OR r.source = 'rappelconso'
RETURN r.id AS id, r.date AS date, r.reason AS reason, r.title AS title, r.url AS url, pl.code AS plant,
       r.source AS source, r.allergen AS allergen""")
        seen, tested, hits, base, per = set(), 0, 0, 0.0, collections.Counter()
        per_hit, examples = collections.Counter(), []
        n_pl = len(handled_all) or 1
        for r in recs:
            found = notice_allergens(r)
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


# ---------------------------------------------------------------- recall cascade backtest (cascade_backtest.py)
# About 10 s of Python (bootstrap intervals): computed once in the background at startup, then served from memory.
_CASCADE = {"done": threading.Event(), "res": None, "log": [], "err": None}


def _cascade_job():
    try:
        q = Q()
        _CASCADE["res"] = cascade_backtest.compute(q)
        _CASCADE["log"] = q.log
    except Exception as e:   # e.g. a store without Recall nodes: the route answers 503, the app keeps running
        _CASCADE["err"] = f"{type(e).__name__}: {e}"
        print("cascade backtest unavailable:", _CASCADE["err"])
    finally:
        _CASCADE["done"].set()


threading.Thread(target=_cascade_job, name="cascade-backtest", daemon=True).start()


@app.get("/api/recalls/cascade-backtest")
def recall_cascade_backtest():
    """Is a recall at a plant followed by more notices at that plant than chance would predict? French notices, time-aware,
    against plants of the same size with no recent notice; 95% intervals by bootstrap over plants (cascade_backtest.py)."""
    _CASCADE["done"].wait(timeout=60)
    if not _CASCADE["res"]:
        raise HTTPException(503, "cascade backtest unavailable: " + (_CASCADE["err"] or "still computing"))
    q = Q()
    q.log = list(_CASCADE["log"])
    return reply(q, **_CASCADE["res"])


@app.get("/api/allergens/overview")
def allergens_overview():
    """The 14 EU label allergens: how many products contain each one (recipe) or may contain it (traces), and every
    RappelConso notice about an undeclared allergen, with its plant and whether another product of that plant already listed
    the allergen in Open Food Facts (a lead, not a prediction: OFF data is today's snapshot)."""
    def go():
        q = Q()
        tot = q("""
MATCH (p:Product)
RETURN count(p) AS products, sum(CASE WHEN p.has_allergen_info THEN 1 ELSE 0 END) AS with_info""")[0]
        contains = {r["k"]: r["n"] for r in q("""
MATCH (p:Product) WHERE p.has_allergen_info
UNWIND p.allergens AS a
RETURN a AS k, count(*) AS n""")}
        traces = {r["k"]: r["n"] for r in q("""
MATCH (p:Product) WHERE p.has_allergen_info
UNWIND p.traces AS a
RETURN a AS k, count(*) AS n""")}
        recs = q(f"""
MATCH (r:Recall) WHERE {GRAPH_LINK} AND {ACTIVE}
OPTIONAL MATCH (r)-[:AT_PLANT]->(pl:Plant)
RETURN r.id AS id, r.date AS date, r.title AS title, r.reason AS reason, r.url AS url, r.image AS image,
       r.source AS source, r.allergen AS allergen, r.country AS country, r.authority AS authority, r.lang AS lang, r.title_en AS title_en, r.link AS link,
       collect(pl.code) AS plants""")
        notices = [dict(r, allergens=notice_allergens(r)) for r in recs]
        for n in notices:
            n.pop("allergen", None)
        notices = [r for r in notices if r["allergens"]]
        codes = sorted({c for r in notices for c in r["plants"] or []})
        # what the OTHER products of each plant list (recipe or traces), per notice
        rows = q("""
MATCH (pl:Plant)<-[:MADE_AT]-(p:Product) WHERE pl.code IN $codes AND p.has_allergen_info
OPTIONAL MATCH (r:Recall)-[:RECALLS]->(p)
RETURN pl.code AS plant, p.allergens AS al, p.traces AS tr, collect(r.id) AS recalls""", {"codes": codes}) if codes else []
        by = collections.defaultdict(list)
        for r in rows:
            by[r["plant"]].append(r)
        per = collections.Counter()
        for n in notices:
            for a in n["allergens"]:
                per[a] += 1
            others = [x for c in n["plants"] or [] for x in by.get(c, []) if n["id"] not in (x["recalls"] or [])]
            if not n["plants"]:
                n["status"] = "no_plant"
            elif not others:
                n["status"] = "no_data"
            else:
                handled = set().union(*[set(x["al"] or []) | set(x["tr"] or []) for x in others])
                n["listed"] = sorted(handled & set(n["allergens"]))
                n["status"] = "listed" if n["listed"] else "not_listed"
            n["reason"] = (n["reason"] or "")[:220]
        notices.sort(key=lambda r: str(r["date"] or ""), reverse=True)
        return reply(q, products=tot["products"], with_info=tot["with_info"],
                     allergens=[{"k": a, "contains": contains.get(a, 0), "traces": traces.get(a, 0), "notices": per.get(a, 0)}
                                for a in EU14],
                     notices=notices, statuses=dict(collections.Counter(n["status"] for n in notices)))
    return cached(("allergens_overview",), go)


# ---------------------------------------------------------------- multi-hop views (cascade_backtest.NETWORK_QUERY, WHY_QUERY)
# generic family names that say nothing about who makes the product ('le Marché', 'Terroir'): network card only
NETWORK_GENERIC = {"le-marche", "marche", "terroir", "terroirs", "du-terroir", "produits-du-terroir", "le-fromager",
                   "fromager", "le-boucher", "le-charcutier", "le-traiteur", "le-poissonnier", "la-ferme", "nos-produits"}
# retailers, 'sans-marque' and generic names tie a plant to hundreds of others
NETWORK_SKIP = sorted(RETAILERS | {"sans-marque"} | NOT_A_BRAND | NETWORK_GENERIC)


def _same_commune(a, b):
    """An EMB packager code and an approved plant of the same French commune (EMB-25155 / FR-25-155-001): one site."""
    def commune(c):
        m = re.match(r"^EMB-(\d[0-9AB]\d{3})", c or "") or re.match(r"^FR-(\d{2}|2A|2B)-(\d{3})-", c or "")
        return (m.group(1) + (m.group(2) if m.lastindex == 2 else "")) if m else None
    ca, cb = commune(a), commune(b)
    return bool(ca and cb and ca == cb)


_OWN_LABELS = None


def own_label_families():
    """Family keys the front shows as supermarket own labels or retailers: the famType rule of static/sp.js (its RETAIL
    list: the name, its first two words, or its first word) and the logos roles 'own-label' and 'retailer'. Read once."""
    global _OWN_LABELS
    if _OWN_LABELS is None:
        import unicodedata
        rset = set()
        try:
            m = re.search(r"const RETAIL = \[(.*?)\];", open(os.path.join(HERE, "static", "sp.js"), encoding="utf-8").read(), re.S)
            rset = set(re.findall(r"'([^']*)'", m.group(1))) if m else set()
        except OSError:
            pass

        def norm(x):
            x = unicodedata.normalize("NFD", x or "")
            x = "".join(ch for ch in x if not unicodedata.combining(ch)).lower()
            return re.sub(r"[^a-z0-9+]+", " ", x).strip()

        def retail(name):
            n = norm(name)
            if not n:
                return False
            w = n.split(" ")
            return n in rset or " ".join(w[:2]) in rset or (len(w[0]) > 2 and w[0] in rset)
        # corporate names of the big chains ('Groupe Carrefour', 'CMI (Carrefour Marchandises Internationales)',
        # 'Marché Franprix'): the chain's key inside the family key; short or common chain names are not searched this way
        chains = sorted(k for k in RETAILERS if len(k) >= 4 and k not in {
            "plus", "match", "action", "real", "kiwi", "meny", "coop", "spar", "netto", "penny", "iceland", "centra",
            "consum", "unes", "sisa", "selex", "maxi", "prisma", "alepa", "metro", "salling", "manor", "costco", "tegut"})
        chain_re = re.compile(r"(?:^|-)(?:" + "|".join(map(re.escape, chains)) + r")(?:-|$)")
        rows, _ = run("MATCH (f:BrandFamily) RETURN f.key AS key, f.name AS name")
        keys = {r["key"] for r in rows if retail(r["name"]) or retail(r["key"].replace("-", " ")) or chain_re.search(r["key"])}
        try:
            logos = json.load(open(os.path.join(HERE, "static", "assets", "logos", "logos.json"))).get("logos", {})
            brands, _ = run("MATCH (b:Brand)-[:IN_FAMILY]->(f:BrandFamily) RETURN b.key AS b, f.key AS f")
            by_compact = {r["b"].replace("-", ""): r["f"] for r in brands}
            fam_keys = {r["key"] for r in rows}
            for k, v in logos.items():
                if v.get("role") in ("own-label", "retailer"):
                    fk = by_compact.get(k[2:]) if k.startswith("b:") else (k if k in fam_keys else None)
                    if fk:
                        keys.add(fk)
        except (OSError, ValueError):
            pass
        _OWN_LABELS = keys
    return _OWN_LABELS


def plant_network(q, code):
    """Plants that make products for the same brand families as this plant (retailers, supermarket own labels and
    'sans-marque' left out: the card is about independent brands sharing plants),
    with their notices of the last 180 days before the latest one, and no EMB code of the plant's own commune."""
    last = q("MATCH (r:Recall) RETURN max(r.date) AS d")[0]["d"] or "2026-12-31"
    since = (datetime.date.fromisoformat(str(last)[:10]) - datetime.timedelta(days=180)).isoformat()
    skip = sorted(set(NETWORK_SKIP) | own_label_families())   # independent brands only: no retailer, no own label
    rows = q(cascade_backtest.NETWORK_QUERY, {"code": code, "skip": skip, "since": since})
    q.log[-1]["params"] = dict(q.log[-1]["params"], skip=f"[{len(skip)} family keys: retailers, own labels, generic names]")
    rows = [r for r in rows if not _same_commune(code, r["plant"])]
    # an EMB code in the commune of an approved plant already listed is the same site, seen through its packager code
    rows = [r for r in rows if not (r["plant"].startswith("EMB-") and any(
        o is not r and not o["plant"].startswith("EMB-") and _same_commune(o["plant"], r["plant"]) for o in rows))]
    return {"since": since, "plants": rows[:16]}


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
       r.country AS country, r.authority AS authority, r.lang AS lang, r.title_en AS title_en, r.link AS link, 'health mark' AS via
UNION
MATCH (r:Recall)-[:RECALLS]->(:Product)-[:MADE_AT]->(pl:Plant {code: $code})
RETURN r.id AS id, r.date AS date, r.title AS title, r.reason AS reason, r.url AS url, r.image AS image,
       r.country AS country, r.authority AS authority, r.lang AS lang, r.title_en AS title_en, r.link AS link, 'barcode' AS via""", p)
        seen, recs = set(), []
        for r in sorted(recalls, key=lambda r: r["date"] or "", reverse=True):
            if r["id"] not in seen:
                seen.add(r["id"]); recs.append(r)
        net = plant_network(q, code)
        return reply(q, plant=info[0], families=fams, links=links, products=prods, recalls=recs[:30], network=net,
                     scores=plant_scores(q, code), additives=_plant_additives_for(q, code, lang),
                     groups=_plant_groups(q, code), ingredients=_plant_ingredients(q, code))   # v10 layers
    return cached(("plant", code, lang), go)


@app.get("/api/recalls/top")
def recalls_top(limit: int = 40):
    limit = max(5, min(limit, 100))

    def go():
        q = Q()
        rows = q("""
MATCH (r:Recall)-[:AT_PLANT]->(pl:Plant)
WHERE r.n_siblings > 0 AND coalesce(r.status, '') <> 'lifted'
WITH r, collect(pl.code) AS plants
RETURN r.id AS id, r.date AS date, r.title AS title, r.reason AS reason, r.image AS image,
       r.n_siblings AS siblings, r.n_sibling_families AS families, r.n_sibling_countries AS countries, plants,
       r.country AS country, r.authority AS authority, r.lang AS lang, r.title_en AS title_en, r.link AS link
ORDER BY siblings DESC, countries DESC LIMIT $limit""", {"limit": limit})
        feat = q("""
MATCH (r:Recall)-[:AT_PLANT]->(pl:Plant)
WHERE r.id IN $ids AND coalesce(r.status, '') <> 'lifted'
WITH r, collect(pl.code) AS plants
RETURN r.id AS id, r.date AS date, r.title AS title, r.reason AS reason, r.image AS image,
       r.n_siblings AS siblings, r.n_sibling_families AS families, r.n_sibling_countries AS countries, plants,
       r.country AS country, r.authority AS authority, r.lang AS lang, r.title_en AS title_en, r.link AS link""",
                 {"ids": FEATURED_RECALLS})
        for f in feat:
            f["featured"] = True
        ids = {f["id"] for f in feat}
        rows = feat + [r for r in rows if r["id"] not in ids]
        return reply(q, recalls=rows)
    return cached(("rtop", limit), go)


# link filter of /api/recalls: a fixed list of conditions (never text from the request inside the Cypher)
LINK_FILTERS = {"barcode": "r.link CONTAINS 'barcode'", "health_mark": "r.link CONTAINS 'health_mark'",
                "graph": GRAPH_LINK, "brand_name": "r.link = 'brand_name'", "photo": "r.link CONTAINS 'photo'",
                "likely_product": "r.link = 'likely_product'"}


@app.get("/api/recalls")
def recalls_list(country: str = "", link: str = "", limit: int = 30, offset: int = 0):
    """Every notice in the graph, newest first, with its country and how it reaches the graph (r.link). Filters:
    country (ISO code of the authority), link (barcode, health_mark, graph = barcode or mark, brand_name, photo).
    Counts per country (for the current link filter) and per link type (for the current country) come with the list."""
    country = re.sub(r"[^A-Za-z]", "", country or "")[:2].upper()
    link = link if link in LINK_FILTERS else ""
    limit, offset = max(1, min(limit, 100)), max(0, min(offset, 20000))

    def go():
        q = Q()
        cond = " AND ".join(c for c in [("r.country = $country" if country else ""), LINK_FILTERS.get(link, "")] if c)
        where = ("WHERE " + cond) if cond else ""
        p = {"country": country or None, "limit": limit, "offset": offset}
        rows = q(f"""
MATCH (r:Recall) {where}
OPTIONAL MATCH (r)-[:NAMES_BRAND]->(f:BrandFamily)
WITH r, collect(f.name)[0..3] AS brands_named
RETURN r.id AS id, r.date AS date, r.title AS title, r.title_en AS title_en, r.reason AS reason, r.image AS image,
       r.brand AS brand, r.country AS country, r.authority AS authority, r.lang AS lang, r.link AS link,
       r.hazard AS hazard, r.n_siblings AS siblings, brands_named
ORDER BY date DESC, id SKIP $offset LIMIT $limit""", p)
        lw = ("WHERE " + LINK_FILTERS[link]) if link else ""
        # n: recalls (a lifted one is not); listed: the notices of the list, lifted ones included (for paging)
        by_country = q(f"""
MATCH (r:Recall) {lw}
RETURN r.country AS code, sum(CASE WHEN {ACTIVE} THEN 1 ELSE 0 END) AS n, count(r) AS listed ORDER BY n DESC""")
        cw = "WHERE r.country = $country" if country else ""
        links = q(f"""
MATCH (r:Recall) {cw}
RETURN r.link AS link, sum(CASE WHEN {ACTIVE} THEN 1 ELSE 0 END) AS n, count(r) AS listed ORDER BY n DESC""",
                  {"country": country or None})
        mine = [c for c in by_country if not country or c["code"] == country]
        total, listed = sum(c["n"] for c in mine), sum(c["listed"] for c in mine)
        return reply(q, recalls=rows, total=total, listed=listed, offset=offset, limit=limit, by_country=by_country,
                     by_link=links, filters={"country": country, "link": link})
    return cached(("recalls", country, link, limit, offset), go)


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
       r.distributors AS distributors, r.country AS country, r.authority AS authority, r.lang AS lang,
       r.source AS source, r.hazard AS hazard, r.pathogen AS pathogen, r.pathogens AS pathogens, r.allergen AS allergen,
       r.link AS link, r.title_en AS title_en, r.gtins_n AS gtins_n, r.lots AS lots,
       coalesce(r.status, '') AS status, coalesce(r.status_date, '') AS status_date,
       coalesce(r.status_reason, '') AS status_reason, coalesce(r.status_url, '') AS status_url""", p)
        if not info:
            raise HTTPException(404, "recall not found")
        # the weak links, kept apart: brand families the notice names, products a pack photo suggests (never "recalled")
        named = q("""
MATCH (r:Recall {id: $id})-[x:NAMES_BRAND]->(f:BrandFamily)
RETURN f.key AS key, f.name AS name, x.how AS how, x.score AS score ORDER BY score DESC, name""", p)
        likely = q("""
MATCH (r:Recall {id: $id})-[x:LIKELY_PRODUCT]->(p:Product)
RETURN p.code AS code, p.name AS name, p.image AS image, x.score AS score, x.method AS method
ORDER BY score DESC LIMIT 24""", p)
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
WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(other) } AND coalesce(r.status, '') <> 'lifted'
  AND ($country IS NULL OR EXISTS { MATCH (other)-[:SOLD_IN]->(c:Country) WHERE c.name = $country OR c.code = $country })
WITH DISTINCT r, other
OPTIONAL MATCH (other)<-[:RECALLS]-(r2:Recall)
WHERE r2.id <> r.id AND ($asof IS NULL OR r2.date <= $asof) AND coalesce(r2.status, '') <> 'lifted'
WITH r, other, collect(r2.date) AS ds
RETURN count(other) AS total,
       sum(CASE WHEN size(ds) > 0 THEN 1 ELSE 0 END) AS with_own,
       sum(CASE WHEN any(x IN ds WHERE x <= r.date) THEN 1 ELSE 0 END) AS before,
       sum(CASE WHEN size(ds) > 0 AND all(x IN ds WHERE x > r.date) THEN 1 ELSE 0 END) AS later""", f)
        t0 = totals[0] if totals else {"total": 0, "with_own": 0, "before": 0, "later": 0}
        t0["to_check"] = t0["total"] - t0["with_own"]
        siblings = q("""
MATCH (r:Recall {id: $id})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(other:Product)
WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(other) } AND coalesce(r.status, '') <> 'lifted'
  AND ($country IS NULL OR EXISTS { MATCH (other)-[:SOLD_IN]->(c:Country) WHERE c.name = $country OR c.code = $country })
OPTIONAL MATCH (other)<-[:RECALLS]-(r2:Recall)
WHERE ($asof IS NULL OR r2.date <= $asof) AND coalesce(r2.status, '') <> 'lifted'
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
RETURN DISTINCT r2.id AS id, r2.date AS date, r2.title AS title, r2.brand AS brand, r2.url AS url,
       r2.country AS country, r2.lang AS lang, r2.title_en AS title_en
ORDER BY date DESC LIMIT 40""", p)
        lifted = (info[0].get("status") or "") == "lifted" or is_lifted(rid)
        allergen_ctx = None if lifted else recall_allergens(q, rid, info[0])
        # v10 layers: the ingredient the notice names, and the company operating the plant it names, with its group
        groups = q(f"""
MATCH (r:Recall {{id: $id}})-[:AT_PLANT]->(pl:Plant)-[o:OPERATED_BY]->(c:Company)
RETURN pl.code AS plant, {GROUP_FIELDS}, o.source AS source, o.kind AS kind""", p)
        return reply(q, recall=info[0], recalled=recalled, plants=plants, siblings=siblings, sibling_totals=t0, other_notices=others,
                     allergen_context=allergen_ctx, names_brands=named, likely_products=likely,
                     cascade=None if lifted else _episode_for(rid), filters={"asof": asof, "country": country},
                     ingredients=_recall_ingredients(q, rid), groups=groups)
    return cached(("recall", rid, asof, country), go)


_DETAILS = None


def recall_details():
    """Lot lines, sale period and printed health mark of each notice: data/recall_details.json (RappelConso, made by
    scripts/recall_details.py) and data/recall_details_eu.json (European notices, written by the build)."""
    global _DETAILS
    if _DETAILS is None:
        d = {}
        for f in (DETAILS_FR, DETAILS_EU):
            if os.path.exists(f):
                try:
                    d.update(json.load(open(f)))
                except ValueError as e:
                    print("recall details not loaded:", f, e)
        _DETAILS = d
    return _DETAILS


@app.get("/api/why/{rid}/{code}")
def why(rid: str, code: str):
    """Why is this product on the check list of this recall? The graph path, then its own notices, kept apart."""
    def go():
        q = Q()
        p = {"id": rid, "code": code}
        path = q("""
MATCH (r:Recall {id: $id})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(o:Product {code: $code})
WHERE coalesce(r.status, '') <> 'lifted'
OPTIONAL MATCH (o)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
OPTIONAL MATCH (o)-[:SOLD_IN]->(c:Country)
RETURN r.id AS recall, r.date AS date, r.title AS title, r.brand AS recall_brand, r.health_mark AS printed_mark,
       r.title_en AS recall_title_en, r.lang AS recall_lang, r.country AS recall_country, r.authority AS recall_authority,
       r.url AS url, pl.code AS plant, pl.country AS plant_country, pl.n_products AS plant_products,
       o.code AS code, o.name AS name, o.image AS image, o.nutriscore AS nutriscore, o.nova AS nova,
       o.greenscore AS greenscore, o.allergens AS allergens, o.traces AS traces, o.has_allergen_info AS has_allergen_info,
       collect(DISTINCT f.name) AS brands, collect(DISTINCT c.name) AS sold_in""", p)
        if not path:
            raise HTTPException(404, "no path from this recall to this product")
        d0 = path[0]
        own = q("""
MATCH (o:Product {code: $code})<-[:RECALLS]-(r2:Recall)
WHERE r2.id <> $id AND coalesce(r2.status, '') <> 'lifted'
RETURN r2.id AS id, r2.date AS date, r2.title AS title, r2.reason AS reason, r2.brand AS brand, r2.url AS url,
       r2.country AS country, r2.lang AS lang, r2.title_en AS title_en, r2.authority AS authority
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
        chain = q(cascade_backtest.WHY_QUERY, {"rid": rid, "code": code})
        return reply(q, path=d0, own_notices=own, plant_allergens=shared_allergens(q, d0["plant"], code, d0),
                     chain=chain[0] if chain else None,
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
    """GTIN -> recall ids, from the lot lines of every notice in the graph, French and European (covers products outside
    our graph too: a scan of a barcode recalled abroad finds the notice)."""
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


_OFF_CACHE = collections.OrderedDict()   # bounded: 5,000 products looked up
_OFF_CALLS = collections.deque()          # times of the calls to Open Food Facts in the last minute
_OFF_LOCK = threading.Lock()
OFF_CALLS_PER_MIN = int(os.environ.get("SP_OFF_CALLS_PER_MIN") or 60)   # whole server: never a flood towards OFF


def off_lookup(code):
    """Product outside our graph: name, image and scores from the Open Food Facts API (cached, 4 s timeout)."""
    with _OFF_LOCK:
        if code in _OFF_CACHE:
            return _OFF_CACHE[code]
        now = time.time()
        while _OFF_CALLS and now - _OFF_CALLS[0] > 60:
            _OFF_CALLS.popleft()
        if len(_OFF_CALLS) >= OFF_CALLS_PER_MIN:
            return None             # over the budget: answered as unknown, not cached (asked again later)
        _OFF_CALLS.append(now)
    import urllib.request
    res = None
    try:
        url = f"https://world.openfoodfacts.org/api/v2/product/{code}.json?fields=code,product_name,brands,image_small_url,nutriscore_grade,nova_group,environmental_score_grade,allergens_tags,traces_tags,emb_codes_tags,countries_tags"
        req = urllib.request.Request(url, headers={"User-Agent": "Whopakit/1.0 (open data project; https://whopakit.org)"})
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
    with _OFF_LOCK:
        _OFF_CACHE[code] = res
        while len(_OFF_CACHE) > 5000:
            _OFF_CACHE.popitem(last=False)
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
        own = q(f"""
MATCH (r:Recall) WHERE r.id IN $ids
RETURN r.id AS id, r.date AS date, r.title AS title, r.reason AS reason, r.risk AS risk, r.url AS url, r.image AS image,
       r.brand AS brand, r.country AS country, r.authority AS authority, r.lang AS lang, r.title_en AS title_en, r.link AS link ORDER BY date DESC""", {"ids": sorted(rids)}) if rids else []
        D = recall_details()
        for n in own:
            det = D.get(str(n["id"]), {})
            n["lots"] = [l for l in det.get("lots", []) if re.sub(r"\D", "", str(l.get("gtin") or "")).lstrip("0") in {v.lstrip("0") for v in variants}][:8]
            n["sale_from"], n["sale_to"] = det.get("sale_from", ""), det.get("sale_to", "")
        if not prod:
            live = off_lookup(code)
            return reply(q, product=live, in_graph=False, plants=[], own_recalls=own, plant_recalls=[], sisters=[],
                         sister_total=0, scores=None, plant_allergens=None, likely_recalls=[])
        # a pack photo of a notice suggests this product: shown apart, never as its own recall
        likely = q(f"""
MATCH (r:Recall)-[x:LIKELY_PRODUCT]->(p:Product {{code: $code}})
RETURN r.id AS id, r.date AS date, r.title AS title, r.url AS url, r.country AS country, r.authority AS authority, r.lang AS lang, r.title_en AS title_en, r.link AS link, x.score AS score, x.method AS method
ORDER BY date DESC LIMIT 12""", {"code": prod["code"]})
        plants = q("""
MATCH (p:Product {code: $code})-[:MADE_AT]->(pl:Plant)
RETURN pl.code AS code, pl.country AS country, pl.kind AS kind, pl.n_products AS products, pl.n_families AS families,
       pl.n_countries AS countries, pl.n_recalls AS recalls
ORDER BY CASE WHEN pl.kind = 'approved' THEN 0 ELSE 1 END, products DESC""", {"code": prod["code"]})
        main = plants[0]["code"] if plants else None
        prec = q("""
MATCH (p:Product {code: $code})-[:MADE_AT]->(pl:Plant)<-[:AT_PLANT]-(r:Recall)
WHERE NOT r.id IN $own
RETURN DISTINCT r.id AS id, r.date AS date, r.title AS title, r.reason AS reason, r.url AS url, r.brand AS brand, pl.code AS plant,
       r.country AS country, r.authority AS authority, r.lang AS lang, r.title_en AS title_en, r.link AS link
ORDER BY date DESC LIMIT 12""", {"code": prod["code"], "own": sorted(rids)}) if plants else []
        sis = q("""
MATCH (p:Product {code: $code})-[:MADE_AT]->(pl:Plant)<-[:MADE_AT]-(o:Product)
WHERE o.code <> $code
WITH DISTINCT o, pl
OPTIONAL MATCH (o)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
OPTIONAL MATCH (o)<-[:RECALLS]-(r:Recall) WHERE coalesce(r.status, '') <> 'lifted'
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
                     likely_recalls=likely,
                     groups=_product_groups(q, prod["code"]), ingredients=_product_ingredients(q, prod["code"]),  # v10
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
    rid = (body.recall_id or "").strip()[:300] or None   # European ids are long and may hold any letter (a query parameter)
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
RETURN r.id AS id, r.date AS date, r.title AS title, r.url AS url, r.country AS country, r.authority AS authority, r.lang AS lang, r.title_en AS title_en, r.link AS link, collect(pl.code) AS plants""", {"id": rid})
        if rr:
            rec = rr[0]
            rec_plants = set(rec["plants"] or []) if not is_lifted(rid) else set()   # a lifted recall names no plant to ask
    idx = recalls_by_gtin()
    own_ids = {c: sorted({r for v in variants[c] for r in idx.get(v.lstrip("0"), set())}) for c in codes}
    all_ids = sorted({r for ids in own_ids.values() for r in ids})
    notices = {r["id"]: r for r in q("""
MATCH (r:Recall) WHERE r.id IN $ids RETURN r.id AS id, r.date AS date, r.title AS title, r.url AS url, r.country AS country, r.authority AS authority, r.lang AS lang, r.title_en AS title_en, r.link AS link""",
                 {"ids": all_ids})} if all_ids else {}
    plant_list = sorted({pl for p in prods for pl in p["plants"] or []})
    plant_recalls = collections.defaultdict(list)
    if plant_list:
        for r in q("""
MATCH (r:Recall)-[:AT_PLANT]->(pl:Plant) WHERE pl.code IN $plants AND coalesce(r.status, '') <> 'lifted'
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
        if any(not is_lifted(o["id"]) for o in own):
            action = "recalled"          # an official notice names this barcode: check the lots (a lifted one does not)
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
            if not plants and "-" in prefix:
                # the same code written with other dashes in Open Food Facts ('DE-EV-1364' / 'DE-EV1364')
                cc_, _, rest = prefix.partition("-")
                plants = qq("""
MATCH (pl:Plant)
WHERE pl.code STARTS WITH $cc AND replace(pl.code, '-', '') STARTS WITH $compact
RETURN pl.code AS plant, pl.country AS country, pl.kind AS kind, pl.n_products AS products,
       pl.n_families AS families, pl.n_countries AS countries
ORDER BY products DESC LIMIT 15""", {"cc": cc_ + "-", "compact": cc_ + rest.replace("-", "")})
        brands = qq("""
MATCH (f:BrandFamily)
WHERE f.key CONTAINS $key
WITH f LIMIT 8
MATCH (f)<-[:IN_FAMILY]-(:Brand)<-[:HAS_BRAND]-(p:Product)-[:MADE_AT]->(pl:Plant)
RETURN f.name AS family, f.key AS key, pl.code AS plant, pl.country AS country, pl.n_families AS plant_families,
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
WHERE coalesce(r.status, '') <> 'lifted'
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
    limit = max(1, min(limit, 50))
    q, eps = _all_episodes()
    return JSONResponse({"data": _with_plant_names({"cascades": [{k: v for k, v in e.items() if k != "ids"} for e in eps[:limit]]}),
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
WHERE r.date >= $start AND coalesce(r.status, '') <> 'lifted'
RETURN r.id AS id, r.date AS date, r.title AS title, r.brand AS brand, r.reason AS reason, r.url AS url,
       r.image AS image, r.country AS country, r.lang AS lang, r.title_en AS title_en, r.authority AS authority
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
# ---------------------------------------------------------------- v10 layers: corporate groups and ingredients
# Store v10 adds (:Company) with OWNED_BY (brand family), OPERATED_BY (plant), PART_OF (company -> parent company),
# (:Ingredient) with HAS_INGREDIENT (product), IS_A (taxonomy), CONCERNS_INGREDIENT (notice names it), and (:Alert):
# a notice that names an ingredient and links to nothing else in the graph. An alert is never a recall of a product.
# On a store without these layers (v9, the example store) every query below returns no row: the v9 answers are unchanged.
ALERT_CAVEAT = ("Ingredient alert: an official notice names this ingredient but lists no barcode, plant or brand of "
                "the graph. It is not a recall of a product of the graph.")
EXPOSURE_CAVEAT = ("Listing the same ingredient does not mean the same lot: these products are the ones to check first, "
                   "not products known to be affected.")
GROUP_FIELDS = ("c.id AS company_id, c.name AS company, c.country AS company_country, c.group_id AS group_id, "
                "c.group_name AS group_name, c.group_members AS group_companies, c.group_plants AS group_plants, "
                "c.group_families AS group_families")
# a notice's ingredient: names it (strict links only: read in the notice text) or names a kind of it (IS_A)
_ING_FIELDS = "i.id AS id, i.name AS name, i.name_fr AS name_fr, i.allergen AS allergen, i.e_number AS e_number"


def _chains(q, ids):
    """PART_OF chain of each company up to its group: [{company, chain: [names], sources: [...]}]."""
    if not ids:
        return []
    return q("""
MATCH path = (c:Company)-[:PART_OF*1..8]->(g:Company)
WHERE c.id IN $ids AND g.id = c.group_id
RETURN c.id AS company_id, [n IN nodes(path) | n.name] AS chain, [x IN relationships(path) | x.source] AS sources
ORDER BY length(path) DESC""", {"ids": sorted(set(ids))})


def _plant_groups(q, code):
    rows = q(f"""
MATCH (pl:Plant {{code: $code}})-[o:OPERATED_BY]->(c:Company)
RETURN {GROUP_FIELDS}, o.source AS source, o.confidence AS confidence, o.kind AS kind""", {"code": code})
    ch = {r["company_id"]: r for r in _chains(q, [r["company_id"] for r in rows if r["group_id"] != r["company_id"]])}
    for r in rows:
        c = ch.get(r["company_id"])
        r["via"] = "operator of the plant"
        r["chain"] = c["chain"] if c else [r["company"]]
        r["chain_sources"] = c["sources"] if c else []
    return rows


def _product_groups(q, code):
    """Companies behind a product: the owner of its brand family, and the operator of its plant, each with its group."""
    rows = q(f"""
MATCH (p:Product {{code: $code}})-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)-[o:OWNED_BY]->(c:Company)
RETURN DISTINCT 'owner of the brand' AS via, f.name AS through, {GROUP_FIELDS}, o.source AS source, o.confidence AS confidence, o.kind AS kind
UNION
MATCH (p:Product {{code: $code}})-[:MADE_AT]->(pl:Plant)-[o:OPERATED_BY]->(c:Company)
RETURN DISTINCT 'operator of the plant' AS via, pl.code AS through, {GROUP_FIELDS}, o.source AS source, o.confidence AS confidence, o.kind AS kind""",
             {"code": code})
    ch = {r["company_id"]: r for r in _chains(q, [r["company_id"] for r in rows if r["group_id"] != r["company_id"]])}
    for r in rows:
        c = ch.get(r["company_id"])
        r["chain"] = c["chain"] if c else [r["company"]]
    return rows


def _product_ingredients(q, code):
    """The product's ingredients kept in the graph (named by notices, or EU-14 allergens, with their sub-ingredients),
    and for each the ingredient (itself or a broader one, through IS_A) that official notices name."""
    rows = q("""
MATCH (p:Product {code: $code})-[h:HAS_INGREDIENT]->(j:Ingredient)
OPTIONAL MATCH (j)-[:IS_A*0..4]->(a:Ingredient)
WHERE a.n_recalls > 0 OR a.n_alerts > 0
WITH j, h, collect(DISTINCT CASE WHEN a IS NULL THEN NULL
                   ELSE {id: a.id, name: a.name, recalls: a.n_recalls, alerts: a.n_alerts} END) AS named_as
RETURN j.id AS id, j.name AS name, j.name_fr AS name_fr, j.allergen AS allergen, h.rank AS rank, named_as
ORDER BY rank""", {"code": code})
    for r in rows:
        r["named_as"] = [x for x in r["named_as"] or [] if x]
        r["sensitive"] = bool(r["named_as"] or r["allergen"])
    return rows


def _plant_ingredients(q, code, limit=15):
    """Ingredients named by official notices (itself or through IS_A) among the products of a plant."""
    return q("""
MATCH (pl:Plant {code: $code})<-[:MADE_AT]-(p:Product)-[:HAS_INGREDIENT]->(:Ingredient)-[:IS_A*0..4]->(a:Ingredient)
WHERE (a.n_recalls > 0 OR a.n_alerts > 0) AND NOT a.id IN $generic
RETURN a.id AS id, a.name AS name, a.allergen AS allergen, a.n_recalls AS recalls, a.n_alerts AS alerts,
       count(DISTINCT p) AS products
ORDER BY products DESC LIMIT $limit""", {"code": code, "generic": GENERIC_INGREDIENTS, "limit": limit})


# class words of the taxonomy (huge fan-out, not a raw material): left out of the "sensitive ingredients" lists
GENERIC_INGREDIENTS = ["en:spice", "en:herb", "en:flour"]


def _recall_ingredients(q, rid, label="Recall"):
    return q(f"""
MATCH (r:{label} {{id: $id}})-[c:CONCERNS_INGREDIENT]->(i:Ingredient)
RETURN {_ING_FIELDS}, c.how AS how, c.confidence AS confidence, c.agent AS agent,
       i.n_products AS products_listing_it
ORDER BY confidence DESC, name""", {"id": rid})


def _ingredient_id(raw):
    """An ingredient id from what a person types: 'en:e410', 'E410', 'e410', 'sesame', 'sésame'."""
    t = (raw or "").strip()[:80]
    if not t:
        return None
    cands = [t] if ":" in t else []
    low = t.lower()
    cands += ["en:" + re.sub(r"[\s_]+", "-", low)]
    rows, _ = run("""
MATCH (i:Ingredient) WHERE i.id IN $ids RETURN i.id AS id LIMIT 1""", {"ids": cands})
    if rows:
        return rows[0]["id"]
    rows, _ = run("""
MATCH (i:Ingredient) WHERE toLower(i.name) = $t OR toLower(i.name_fr) = $t
RETURN i.id AS id ORDER BY i.n_products DESC LIMIT 1""", {"t": low})
    return rows[0]["id"] if rows else None


@app.get("/api/ingredient/{iid:path}")
def ingredient(iid: str):
    """One ingredient: IS_A parents and children, the products that list it (or a kind of it), their plants, the
    official notices that name it: recalls (in the graph) and ingredient alerts (kept apart, never a product recall)."""
    key = _ingredient_id(iid)
    if not key:
        raise HTTPException(404, "ingredient not found")

    def go():
        q = Q()
        p = {"id": key}
        info = q("""
MATCH (i:Ingredient {id: $id})
RETURN i.id AS id, i.name AS name, i.name_fr AS name_fr, i.allergen AS allergen, i.e_number AS e_number,
       i.n_products AS products_listing_it, i.n_recalls AS recalls_naming_it, i.n_alerts AS alerts_naming_it""", p)
        if not info:
            raise HTTPException(404, "ingredient not found")
        parents = q("""
MATCH path = (i:Ingredient {id: $id})-[:IS_A*1..6]->(a:Ingredient)
WHERE NOT (a)-[:IS_A]->()
RETURN [n IN nodes(path) | n.id] AS ids, [n IN nodes(path) | n.name] AS chain""", p)
        children = q("""
MATCH (i:Ingredient {id: $id})<-[:IS_A]-(c:Ingredient)
RETURN c.id AS id, c.name AS name, c.n_products AS products ORDER BY products DESC LIMIT 30""", p)
        additive = q("""
MATCH (i:Ingredient {id: $id})-[:IS_ADDITIVE]->(a:Additive)
RETURN a.code AS code, a.name AS name, a.risk AS risk""", p)
        totals = q("""
MATCH (i:Ingredient {id: $id})<-[:IS_A*0..4]-(:Ingredient)<-[:HAS_INGREDIENT]-(p:Product)
WITH DISTINCT p
OPTIONAL MATCH (p)<-[:RECALLS]-(r:Recall) WHERE coalesce(r.status, '') <> 'lifted'
WITH p, count(r) AS own
RETURN count(p) AS products, sum(CASE WHEN own > 0 THEN 1 ELSE 0 END) AS recalled_by_barcode""", p)
        n_plants = q("""
MATCH (i:Ingredient {id: $id})<-[:IS_A*0..4]-(:Ingredient)<-[:HAS_INGREDIENT]-(:Product)-[:MADE_AT]->(pl:Plant)
RETURN count(DISTINCT pl) AS plants""", p)
        if totals:
            totals[0]["plants"] = n_plants[0]["plants"] if n_plants else 0
            totals[0]["never_recalled"] = totals[0]["products"] - totals[0]["recalled_by_barcode"]
        plants = q("""
MATCH (i:Ingredient {id: $id})<-[:IS_A*0..4]-(:Ingredient)<-[:HAS_INGREDIENT]-(p:Product)-[:MADE_AT]->(pl:Plant)
WITH pl, count(DISTINCT p) AS products
OPTIONAL MATCH (pl)-[:OPERATED_BY]->(c:Company)
RETURN pl.code AS code, pl.country AS country, pl.n_products AS plant_products, pl.n_recalls AS plant_recalls, products,
       collect(DISTINCT c.group_name)[0] AS group_name, collect(DISTINCT c.group_id)[0] AS group_id
ORDER BY products DESC LIMIT 30""", p)
        products = q("""
MATCH (i:Ingredient {id: $id})<-[:IS_A*0..4]-(j:Ingredient)<-[:HAS_INGREDIENT]-(p:Product)
WITH p, collect(DISTINCT j.name) AS as_ingredient
OPTIONAL MATCH (p)-[:MADE_AT]->(pl:Plant)
OPTIONAL MATCH (p)<-[:RECALLS]-(r:Recall) WHERE coalesce(r.status, '') <> 'lifted'
WITH p, as_ingredient, collect(DISTINCT pl.code) AS plants, collect(DISTINCT r.id) AS recalls
RETURN p.code AS code, p.name AS name, p.image AS image, as_ingredient, plants, recalls
ORDER BY size(recalls) DESC, CASE WHEN p.image = '' THEN 1 ELSE 0 END, p.code LIMIT 40""", p)
        recalls = q("""
MATCH (i:Ingredient {id: $id})<-[:IS_A*0..4]-(j:Ingredient)<-[c:CONCERNS_INGREDIENT]-(r:Recall)
RETURN DISTINCT r.id AS id, r.date AS date, r.title AS title, r.title_en AS title_en, r.country AS country,
       r.authority AS authority, r.url AS url, r.link AS link, r.hazard AS hazard, j.name AS names, c.how AS how,
       c.agent AS agent
ORDER BY date DESC LIMIT 60""", p)
        alerts = q("""
MATCH (i:Ingredient {id: $id})<-[:IS_A*0..4]-(j:Ingredient)<-[c:CONCERNS_INGREDIENT]-(r:Alert)
RETURN DISTINCT r.id AS id, r.date AS date, r.title AS title, r.title_en AS title_en, r.country AS country,
       r.authority AS authority, r.url AS url, r.hazard AS hazard, j.name AS names, c.how AS how, c.agent AS agent
ORDER BY date DESC LIMIT 60""", p)
        counts = q("""
MATCH (i:Ingredient {id: $id})<-[:IS_A*0..4]-(:Ingredient)<-[:CONCERNS_INGREDIENT]-(r)
WHERE coalesce(r.status, '') <> 'lifted'
RETURN labels(r)[0] AS kind, count(DISTINCT r) AS n, min(r.date) AS first, max(r.date) AS last""", p)
        for a in alerts:
            a["kind"] = "alert"
        by = {c["kind"]: c for c in counts}
        return reply(q, ingredient=info[0], parents=parents, children=children, additive=additive[0] if additive else None,
                     totals=totals[0] if totals else None, plants=plants, products=products,
                     recalls=recalls, recalls_total=(by.get("Recall") or {}).get("n", 0),
                     alerts=alerts, alerts_total=(by.get("Alert") or {}).get("n", 0),
                     first_notice=min([c["first"] for c in counts if c["first"]] or [None]),
                     last_notice=max([c["last"] for c in counts if c["last"]] or [None]),
                     alert_caveat=ALERT_CAVEAT, exposure_caveat=EXPOSURE_CAVEAT)
    return cached(("ingredient", key), go)


@app.get("/api/group/{gid:path}")
def group(gid: str):
    """A corporate group (the top of a PART_OF chain; any member company id leads to its group): companies with the
    chain up to the group, brand families it owns, plants it operates, notices linked through those plants or brands."""
    gid = (gid or "").strip()[:120]
    found, _ = run("MATCH (c:Company {id: $id}) RETURN c.group_id AS g", {"id": gid})
    if not found:
        raise HTTPException(404, "company or group not found")
    g_id = found[0]["g"] or gid

    def go():
        q = Q()
        p = {"gid": g_id}
        info = q("""
MATCH (g:Company {id: $gid})
RETURN g.id AS id, g.name AS name, g.country AS country, g.wikidata AS wikidata, g.siren AS siren,
       g.group_members AS companies, g.group_plants AS plants, g.group_families AS brand_families""", p)
        companies = q("""
MATCH (c:Company) WHERE c.group_id = $gid
RETURN c.id AS id, c.name AS name, c.country AS country, c.depth AS depth, c.n_plants AS plants,
       c.n_families AS brand_families
ORDER BY depth, plants DESC, name LIMIT 300""", p)
        chains = q("""
MATCH path = (c:Company)-[:PART_OF*1..8]->(g:Company {id: $gid})
RETURN c.id AS company_id, [n IN nodes(path) | n.name] AS chain, [x IN relationships(path) | x.source] AS sources
ORDER BY length(path) DESC, company_id LIMIT 40""", p)
        families = q("""
MATCH (c:Company)<-[o:OWNED_BY]-(f:BrandFamily) WHERE c.group_id = $gid
OPTIONAL MATCH (f)<-[:IN_FAMILY]-(:Brand)<-[:HAS_BRAND]-(pr:Product)
RETURN f.key AS key, f.name AS name, c.name AS owner, o.source AS source, o.confidence AS confidence, o.kind AS kind,
       count(DISTINCT pr) AS products
ORDER BY products DESC LIMIT 100""", p)
        plants = q("""
MATCH (c:Company)<-[o:OPERATED_BY]-(pl:Plant) WHERE c.group_id = $gid
RETURN pl.code AS code, pl.country AS country, pl.n_products AS products, pl.n_families AS families,
       pl.n_recalls AS recalls, c.name AS operator, o.source AS source
ORDER BY products DESC, code LIMIT 200""", p)
        recalls = q(f"""
MATCH (c:Company)<-[:OPERATED_BY]-(pl:Plant)<-[:AT_PLANT]-(r:Recall) WHERE c.group_id = $gid
RETURN r.id AS id, r.date AS date, r.title AS title, r.title_en AS title_en, r.country AS country, r.url AS url,
       r.link AS link, pl.code AS through, 'health mark of a group plant' AS via
UNION
MATCH (c:Company)<-[:OPERATED_BY]-(pl:Plant)<-[:MADE_AT]-(pr:Product)<-[:RECALLS]-(r:Recall) WHERE c.group_id = $gid
RETURN r.id AS id, r.date AS date, r.title AS title, r.title_en AS title_en, r.country AS country, r.url AS url,
       r.link AS link, pl.code AS through, 'barcode of a product made at a group plant' AS via
UNION
MATCH (c:Company)<-[:OWNED_BY]-(f:BrandFamily)<-[:IN_FAMILY]-(:Brand)<-[:HAS_BRAND]-(pr:Product)<-[:RECALLS]-(r:Recall)
WHERE c.group_id = $gid
RETURN r.id AS id, r.date AS date, r.title AS title, r.title_en AS title_en, r.country AS country, r.url AS url,
       r.link AS link, f.name AS through, 'barcode of a product of a group brand' AS via""", p)
        seen, recs = {}, []
        for r in sorted(recalls, key=lambda r: str(r["date"] or ""), reverse=True):
            if r["id"] in seen:
                if r["via"] not in seen[r["id"]]["via"]:
                    seen[r["id"]]["via"] += "; " + r["via"]
                continue
            seen[r["id"]] = r
            recs.append(r)
        named = q("""
MATCH (c:Company)<-[:OWNED_BY]-(f:BrandFamily)<-[x:NAMES_BRAND]-(r:Recall) WHERE c.group_id = $gid
RETURN r.id AS id, r.date AS date, r.title AS title, r.country AS country, r.url AS url, f.name AS brand_named
ORDER BY date DESC LIMIT 30""", p)
        return reply(q, group=info[0] if info else {"id": g_id}, asked=gid, companies=companies, chains=chains,
                     brand_families=families, plants=plants, recalls=recs[:80],
                     recalls_total=sum(1 for r in recs if not is_lifted(r["id"])),
                     notices_naming_a_group_brand=named,
                     caution="Same group does not mean same line or same batch: a lead to check, not a finding.")
    return cached(("group", g_id), go)


@app.get("/api/alert/{aid:path}")
def alert(aid: str):
    """An ingredient alert (store v10): an official notice that names an ingredient and links to nothing else in the
    graph. Its ingredients, and how many products of the graph list them. Never a recall of a product."""
    aid = (aid or "").strip()[:300]

    def go():
        q = Q()
        info = q("""
MATCH (a:Alert {id: $id})
RETURN a.id AS id, a.date AS date, a.title AS title, a.title_en AS title_en, a.reason AS reason, a.url AS url,
       a.country AS country, a.authority AS authority, a.lang AS lang, a.source AS source, a.hazard AS hazard,
       a.pathogen AS pathogen, a.pathogens AS pathogens, a.allergen AS allergen, a.link AS link,
       coalesce(a.status, '') AS status, coalesce(a.status_date, '') AS status_date,
       coalesce(a.status_reason, '') AS status_reason, coalesce(a.status_url, '') AS status_url""", {"id": aid})
        if not info:
            raise HTTPException(404, "alert not found")
        return reply(q, alert=info[0], kind="alert", caveat=ALERT_CAVEAT, ingredients=_recall_ingredients(q, aid, "Alert"))
    return cached(("alert", aid), go)


# ---------------------------------------------------------------- the rings around a recall (store v10)
# Ring 0: the barcodes the notice recalls. Ring 1: the other products of the same plant (2 or 3 hops). Ring 2: products
# that list the contaminated ingredient the notice names, or a kind of it (IS_A, up to 6 hops). Ring 3: products of the
# other plants and brands of the same corporate group (OPERATED_BY / OWNED_BY / PART_OF*, up to 12 hops).
# A notice limited to one plant ("only packs marked FR 25.155.001 CE", recall_scope) starts rings 1 and 3 from that
# plant only: the other plants of the same barcode are left out, as the notice says (answer field `scope`).
# Strict figures: RECALLS and AT_PLANT only (no brand name, no photo guess), CONCERNS_INGREDIENT read in the notice text
# (the store holds no other), corporate links read in a register (kind = 'register', no name match) unless links=all.
RINGS = {0: ("same barcode", "the products whose barcode the notice lists"),
         1: ("same plant", "other products made at a plant the notice names (or at the plant of a recalled product)"),
         2: ("same ingredient", "products that list the contaminated ingredient the notice names, or a kind of it"),
         3: ("same group", "products of the other plants and brands of the corporate group behind the plant or the brand")}
RINGS_CAVEAT = ("A ring is a list of products to check first, never a list of affected products: same plant, same "
                "ingredient or same group does not mean same line or same batch.")
_PATH_RET = ("RETURN length(path) AS hops, [n IN nodes(path) | labels(n)[0]] AS labels, "
             "[n IN nodes(path) | coalesce(n.name, n.title, n.code, n.id)] AS nodes, "
             "[n IN nodes(path) | coalesce(n.code, n.id, n.key)] AS keys, [x IN relationships(path) | type(x)] AS rels "
             "ORDER BY hops LIMIT 1")
# Notices that limit the recall to one plant (RappelConso text: "only packs marked FR 25.155.001 CE are concerned"),
# from static/data/recall_oval_scope.json (written rules on the notice text, hand-checked): id -> scope_kind, concerned_marks, other_plants_same_gtin
# (the other plants Open Food Facts gives for the same barcodes), quote, url. No file: no scope, rings as before.
OVAL_SCOPE_FILE = os.environ.get("SP_OVAL_SCOPE") or os.path.join(HERE, "static", "data", "recall_oval_scope.json")
_OVAL_SCOPE = None


def oval_scope_notices():
    global _OVAL_SCOPE
    if _OVAL_SCOPE is None:
        try:
            with open(OVAL_SCOPE_FILE, encoding="utf-8") as f:
                _OVAL_SCOPE = json.load(f).get("notices") or {}
        except FileNotFoundError:
            _OVAL_SCOPE = {}
        except Exception as e:
            print("oval scope not loaded:", e)
            _OVAL_SCOPE = {}
    return _OVAL_SCOPE


def recall_scope(rid):
    """The scope of a notice limited to one plant, None if it has none: the marks it concerns and the plants it leaves
    out (the other plants of the same barcodes that are not among the concerned marks). A plant of the same commune as
    a concerned mark is never left out (EMB-25155 and FR-25-155-001 are one site), and with no concerned mark (a code
    after the barcode that names no plant) nothing is left out."""
    n = oval_scope_notices().get(str(rid))
    if not isinstance(n, dict):
        return None
    marks = [m for m in n.get("concerned_marks") or [] if m]
    meta, excluded, seen = plants_fr(), [], set()
    for o in (n.get("other_plants_same_gtin") or []) if marks else []:
        c = (o or {}).get("code")
        if not c or c in seen or c in marks or any(_same_commune(c, m) for m in marks):
            continue
        seen.add(c)
        m = meta.get(c) or {}
        excluded.append({"code": c, "name": o.get("name") or m.get("name"), "town": o.get("town") or m.get("town")})
    out = {"kind": n.get("scope_kind"), "concerned_marks": marks, "excluded": excluded, "quote": n.get("quote"),
           "url": n.get("url")}
    if n.get("codes_after_barcode"):
        out["codes_after_barcode"] = n["codes_after_barcode"]
    return out


def _rings(q, rid, asof=None, links="strict", own_labels=None):
    """The four rings of one recall, read with q (a Q, or a TxQ inside the what-if transaction). None if no recall."""
    strict = links != "all"
    kind = "AND all(x IN ps WHERE x.kind = 'register')" if strict else ""
    head = q("""
MATCH (r:Recall {id: $id})
RETURN r.id AS id, r.date AS date, r.title AS title, r.title_en AS title_en, r.country AS country, r.url AS url,
       r.link AS link, r.hazard AS hazard""", {"id": rid})
    if not head:
        return None
    rec = head[0]
    if is_lifted(rid):   # a lifted recall sends no one to check anything: no ring (seventh review)
        return {"recall": rec, "as_of": asof, "links": "strict" if strict else "all", "scope": None, "rings": [],
                "summary": {}, "lifted": True, "caveat": RINGS_CAVEAT,
                "note": "The authority lifted this recall: it is no recall, and no product is to check around it."}
    ref = str(rec["date"] or "")[:10]
    p = {"id": rid}
    out, taken = [], set()

    def ring(k, codes, extra=None, note=None, path=None):
        """Counts, own notices of the products (as_of), 20 sorted examples, one full path."""
        codes = sorted(set(codes) - taken)
        taken.update(codes)
        r = {"ring": k, "name": RINGS[k][0], "rule": RINGS[k][1],
             "counts": {"products": len(codes), "plants": 0, "brands": 0}, "own_recalls": {"before": 0, "later": 0},
             "examples": [], "example_path": None}
        if codes:
            c = q("""
MATCH (p:Product) WHERE p.code IN $codes
OPTIONAL MATCH (p)-[:MADE_AT]->(pl:Plant)
OPTIONAL MATCH (p)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
RETURN count(DISTINCT pl) AS plants, count(DISTINCT f) AS brands""", {"codes": codes})[0]
            r["counts"].update(plants=c["plants"], brands=c["brands"])
            own = {x["code"]: x for x in q("""
MATCH (p:Product)<-[:RECALLS]-(r2:Recall)
WHERE p.code IN $codes AND r2.id <> $id AND ($asof IS NULL OR r2.date <= $asof) AND coalesce(r2.status, '') <> 'lifted'
RETURN p.code AS code, min(r2.date) AS first, count(DISTINCT r2) AS n, collect(DISTINCT r2.id)[0..3] AS ids""",
                                           {"codes": codes, "id": rid, "asof": asof})}
            r["own_recalls"] = {"before": sum(1 for x in own.values() if str(x["first"])[:10] <= ref),
                                "later": sum(1 for x in own.values() if str(x["first"])[:10] > ref)}
            pick = sorted(codes, key=lambda c: (0 if c in own else 1, str(own[c]["first"]) if c in own else "", c))[:20]
            det = {x["code"]: x for x in q("""
MATCH (p:Product) WHERE p.code IN $codes
OPTIONAL MATCH (p)-[:MADE_AT]->(pl:Plant)
OPTIONAL MATCH (p)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
RETURN p.code AS code, p.name AS name, p.image AS image, collect(DISTINCT pl.code) AS plants,
       collect(DISTINCT f.name) AS brands""", {"codes": pick})}
            for c in pick:
                e = dict(det.get(c) or {"code": c})
                o = own.get(c)
                e["own_recalls"] = o["ids"] if o else []
                e["status"] = ("recalled before" if o and str(o["first"])[:10] <= ref else
                               "recalled later" if o else "to check")
                r["examples"].append(e)
            if path:
                for pq in path:
                    got = q(pq, dict(extra or {}, id=rid, code=pick[0]))
                    if got:
                        r["example_path"] = dict(got[0], product=pick[0])
                        break
        if note:
            r["note"] = note
        return r

    # ring 0: the barcodes
    n = len(q.log)
    r0 = [x["code"] for x in q("MATCH (r:Recall {id: $id})-[:RECALLS]->(p:Product) RETURN p.code AS code", p)]
    out.append(ring(0, r0, path=["MATCH path = (r:Recall {id: $id})-[:RECALLS]->(p:Product {code: $code}) " + _PATH_RET]))
    out[-1]["cypher"] = [x["cypher"] for x in q.log[n:]]
    # ring 1: the plant. A notice limited to one plant (scope) leaves out the other plants of the same barcode: they are
    # not starting points (passed as $excluded, so the Cypher shows it); the packer code of the same site stays.
    n = len(q.log)
    scope = recall_scope(rid)
    excl = [x["code"] for x in scope["excluded"]] if scope else []
    if excl:
        reached = {x["code"] for x in q("""
MATCH (r:Recall {id: $id})-[:AT_PLANT|RECALLS]->(x)-[:MADE_AT*0..1]->(pl:Plant)
WHERE pl.code IN $excluded
RETURN DISTINCT pl.code AS code""", dict(p, excluded=excl))}
        for x in scope["excluded"]:
            x["reached"] = x["code"] in reached     # the barcode leads there: without the scope it would be in the rings
    plants = [x["code"] for x in q("""
MATCH (r:Recall {id: $id})-[:AT_PLANT|RECALLS]->(x)-[:MADE_AT*0..1]->(pl:Plant)
""" + ("WHERE NOT pl.code IN $excluded\n" if excl else "") + "RETURN DISTINCT pl.code AS code",
                                   dict(p, excluded=excl) if excl else p)]
    r1 = [x["code"] for x in q("""
MATCH (pl:Plant) WHERE pl.code IN $plants
MATCH (pl)<-[:MADE_AT]-(p:Product)
RETURN DISTINCT p.code AS code""", {"plants": plants})] if plants else []
    left_out = [x["code"] for x in scope["excluded"] if x.get("reached")] if excl else []
    note1 = None if plants else (
        "The notice concerns a plant missing from the graph: the other plants its barcode reaches are left out, as the "
        "notice says." if left_out else
        "The notice names no plant of the graph (no health mark, no recalled product with a known plant).")
    out.append(ring(1, r1, note=note1, extra={"excluded": excl} if excl else None,
                    path=["MATCH path = (r:Recall {id: $id})-[:AT_PLANT|RECALLS]->(x)-[:MADE_AT*0..1]->(pl:Plant)"
                          "<-[:MADE_AT]-(p:Product {code: $code}) " + ("WHERE NOT pl.code IN $excluded " if excl else "")
                          + _PATH_RET]))
    out[-1]["plants_left_out"] = left_out
    out[-1]["plants_named"] = plants
    out[-1]["cypher"] = [x["cypher"] for x in q.log[n:]]
    # ring 2: the contaminated ingredient (an undeclared allergen is not a contaminated raw material)
    n = len(q.log)
    named = q("""
MATCH (r:Recall {id: $id})-[c:CONCERNS_INGREDIENT]->(i:Ingredient)
RETURN i.id AS id, i.name AS name, c.agent AS agent, c.how AS how""", p)
    ings = sorted({x["id"] for x in named if x["agent"] != "undeclared_allergen" and x["id"] not in GENERIC_INGREDIENTS})
    r2 = [x["code"] for x in q("""
MATCH (i:Ingredient) WHERE i.id IN $ings
MATCH (i)<-[:IS_A*0..4]-(:Ingredient)<-[:HAS_INGREDIENT]-(p:Product)
RETURN DISTINCT p.code AS code""", {"ings": ings})] if ings else []
    note = None
    if not named:
        note = "The notice names no ingredient in its text (strict links only)."
    elif not ings:
        note = ("The notice names an undeclared allergen or a class word, not a contaminated ingredient: ring 2 stays "
                "empty (see allergen_context on the recall page).")
    out.append(ring(2, r2, extra={"ings": ings}, note=note,
                    path=["MATCH path = (r:Recall {id: $id})-[:CONCERNS_INGREDIENT]->(i:Ingredient)<-[:IS_A*0..4]-"
                          "(:Ingredient)<-[:HAS_INGREDIENT]-(p:Product {code: $code}) WHERE i.id IN $ings " + _PATH_RET]))
    out[-1]["ingredients_named"] = named
    out[-1]["cypher"] = [x["cypher"] for x in q.log[n:]]
    # ring 3: the group, through the plant operator or the owner of the recalled brand (own labels left out: a
    # retailer's label says who sells, not who makes)
    n = len(q.log)
    fams = [x["key"] for x in q("""
MATCH (p:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
WHERE p.code IN $codes RETURN DISTINCT f.key AS key""", {"codes": r0})] if r0 else []
    fams = [f for f in fams if f not in (own_labels or set())]
    groups = q(f"""
MATCH (pl:Plant)-[o:OPERATED_BY]->(:Company)-[ps:PART_OF*0..8]->(g:Company)
WHERE pl.code IN $plants AND ($strict = false OR o.kind = 'register') {kind}
  AND NOT EXISTS {{ MATCH (g)-[y:PART_OF]->() WHERE $strict = false OR y.kind = 'register' }}
RETURN DISTINCT g.id AS id, g.name AS name, 'operator of the plant' AS via
UNION
MATCH (f:BrandFamily)-[o:OWNED_BY]->(:Company)-[ps:PART_OF*0..8]->(g:Company)
WHERE f.key IN $fams AND ($strict = false OR o.kind = 'register') {kind}
  AND NOT EXISTS {{ MATCH (g)-[y:PART_OF]->() WHERE $strict = false OR y.kind = 'register' }}
RETURN DISTINCT g.id AS id, g.name AS name, 'owner of the recalled brand' AS via""",
               {"plants": plants, "fams": fams, "strict": strict})
    gids = sorted({g["id"] for g in groups})
    r3 = [x["code"] for x in q(f"""
MATCH (g:Company) WHERE g.id IN $groups
MATCH (g)<-[ps:PART_OF*0..8]-(:Company)<-[o:OPERATED_BY]-(:Plant)<-[:MADE_AT]-(p:Product)
WHERE ($strict = false OR o.kind = 'register') {kind}
RETURN DISTINCT p.code AS code
UNION
MATCH (g:Company) WHERE g.id IN $groups
MATCH (g)<-[ps:PART_OF*0..8]-(:Company)<-[o:OWNED_BY]-(:BrandFamily)<-[:IN_FAMILY]-(:Brand)<-[:HAS_BRAND]-(p:Product)
WHERE ($strict = false OR o.kind = 'register') {kind}
RETURN DISTINCT p.code AS code""", {"groups": gids, "strict": strict})] if gids else []
    up = (("(r:Recall {id: $id})-[:AT_PLANT|RECALLS]->(x)-[:MADE_AT*0..1]->(pl:Plant)-[:OPERATED_BY]->(:Company)",
           "AND NOT pl.code IN $excluded ") if excl else
          ("(r:Recall {id: $id})-[:AT_PLANT|RECALLS]->(x)-[:MADE_AT*0..1]->(:Plant)-[:OPERATED_BY]->(:Company)", ""),
          ("(r:Recall {id: $id})-[:RECALLS]->(:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(:BrandFamily)-[:OWNED_BY]->(:Company)", ""))
    down = ("(:Company)<-[:OPERATED_BY]-(:Plant)<-[:MADE_AT]-(p:Product {code: $code})",
            "(:Company)<-[:OWNED_BY]-(:BrandFamily)<-[:IN_FAMILY]-(:Brand)<-[:HAS_BRAND]-(p:Product {code: $code})")
    paths = [f"MATCH path = {a}-[:PART_OF*0..8]->(g:Company)<-[:PART_OF*0..8]-{b} WHERE g.id IN $groups {c}"
             "AND ($strict = false OR all(x IN relationships(path) WHERE NOT type(x) IN ['PART_OF', 'OWNED_BY', "
             "'OPERATED_BY'] OR x.kind = 'register')) " + _PATH_RET for a, c in up for b in down]
    out.append(ring(3, r3, extra=dict({"groups": gids, "strict": strict}, **({"excluded": excl} if excl else {})), path=paths,
                    note=None if gids else "No corporate group known behind the plant or the brand (independent "
                                           "company, own label, or operator missing from the official lists)."))
    if gids and not out[-1]["counts"]["products"]:   # e.g. a company that runs this plant only
        out[-1]["note"] = ("The group behind the plant or the brand adds no product beyond the inner rings: no other "
                           "plant or brand of it in the graph.")
    out[-1]["groups"] = groups
    out[-1]["cypher"] = [x["cypher"] for x in q.log[n:]]
    return {"recall": rec, "as_of": asof, "links": "strict" if strict else "all", "scope": scope, "rings": out,
            "summary": {f"ring_{x['ring']}": x["counts"] for x in out}, "caveat": RINGS_CAVEAT}


@app.get("/api/recall/{rid}/rings")
def recall_rings(rid: str, as_of: str = "", asof: str = "", links: str = "strict"):
    """The rings around one recall: same barcode, same plant, same ingredient, same group. as_of (YYYY-MM-DD): only the
    products' own notices published on or before that day count. links=all also follows corporate links matched by name."""
    d = as_of or asof
    d = d if re.match(r"^\d{4}-\d{2}-\d{2}$", d or "") else None
    links = "all" if links == "all" else "strict"
    own = own_label_families()

    def go():
        q = Q()
        res = _rings(q, rid, d, links, own)
        if res is None:
            raise HTTPException(404, "recall not found")
        return reply(q, **res)
    return cached(("rings", rid, d, links), go)


class TxQ:
    """Same interface as Q, but runs on the Relate thread inside an open transaction (what-if): no lock, no queue."""

    def __init__(self):
        self.log = []

    def __call__(self, cypher, params=None):
        t = time.time()
        rows = [_clean({k: r[k] for k in r.keys()}) for r in _db.execute(cypher, params or {})]
        self.log.append({"cypher": cypher.strip(), "params": _log_params(params), "ms": round((time.time() - t) * 1000, 1),
                         "rows": len(rows)})
        return rows


WHATIF_COUNTS = ("MATCH (n) RETURN count(n) AS nodes", "MATCH ()-[x]->() RETURN count(x) AS relationships",
                 "MATCH (r:Recall) RETURN count(r) AS recalls")
# A what-if holds the single Relate connection; its cost grows with ring 2, the products that list the ingredient or a
# kind of it. Measured on the VPS (lot 24, plants FR-72-331-001 and FR-72-264-002): none 0.6 s, E410 (3,195 products)
# 0.77 s, E415 (5,487) 0.92 s, skimmed milk powder (6,096) 1.0 s, pepper (12,246) 1.9 s, wheat flour (14,435) 2.0 to
# 2.3 s, milk (29,077) 5.9 to 6.2 s. Above this many products the public API refuses (422) and points to the browser.
WHATIF_MAX_PRODUCTS = int(os.environ.get("SP_WHATIF_MAX_PRODUCTS") or 6000)
WHATIF_IN_BROWSER = "https://whopakit.org/static/play/index.html#feat=whatif"


@app.get("/api/whatif/plant/{code}")
def whatif_plant(code: str, as_of: str = "", links: str = "strict", ingredient: str = ""):
    """What if this plant were recalled (optionally: for this contaminated ingredient)? A fictitious Recall, its AT_PLANT
    edge (and its CONCERNS_INGREDIENT edge) are written in a Relate transaction, the rings are read inside it, then the
    transaction is ROLLED BACK. The answer carries the store counts read before the transaction, inside it and after
    the rollback: the store is left as it was."""
    code = code.strip().upper()[:40]
    ing = _ingredient_id(ingredient) if ingredient else None   # resolved before the transaction (it takes the lock)
    if ingredient and not ing:
        raise HTTPException(404, "ingredient not found")
    if ing:
        n_ing = run("""
MATCH (i:Ingredient {id: $id})<-[:IS_A*0..4]-(:Ingredient)<-[:HAS_INGREDIENT]-(p:Product)
RETURN count(DISTINCT p) AS n""", {"id": ing})[0][0]["n"]
        if n_ing > WHATIF_MAX_PRODUCTS:
            raise HTTPException(422, {
                "error": "ingredient_too_common",
                "message": f"{ing} is listed by {n_ing:,} products (with its kinds): too many for a live transaction on "
                           f"this public server, which allows up to {WHATIF_MAX_PRODUCTS:,}. Run the what-if without "
                           "the ingredient, or the same transaction in your browser.",
                "ingredient": ing, "products": n_ing, "max_products": WHATIF_MAX_PRODUCTS,
                "run_it_in_your_browser": WHATIF_IN_BROWSER})
    d = as_of if re.match(r"^\d{4}-\d{2}-\d{2}$", as_of or "") else None
    links = "all" if links == "all" else "strict"
    own = own_label_families()      # read before the transaction (it caches its own queries)
    fake = "whatif-" + re.sub(r"[^A-Z0-9-]", "", code) + ("-" + re.sub(r"[^a-z0-9-]", "", ing) if ing else "")
    today = datetime.date.today().isoformat()

    def job():
        q = TxQ()
        counts = lambda: {k: v for c in WHATIF_COUNTS for k, v in q(c)[0].items()}
        if not q("MATCH (pl:Plant {code: $code}) RETURN pl.code AS code", {"code": code}):
            return None
        before = counts()
        _db.autocommit = False
        try:
            q("""
CREATE (r:Recall {id: $id, date: $date, title: 'what-if: this plant is recalled', link: 'health_mark', whatif: true})
WITH r MATCH (pl:Plant {code: $code}) CREATE (r)-[:AT_PLANT]->(pl)""", {"id": fake, "date": today, "code": code})
            if ing:
                q("""
MATCH (r:Recall {id: $id}) MATCH (i:Ingredient {id: $ing})
CREATE (r)-[:CONCERNS_INGREDIENT {how: 'whatif', confidence: 1.0, agent: 'whatif'}]->(i)""", {"id": fake, "ing": ing})
            inside = counts()
            res = _rings(q, fake, d, links, own)
        finally:
            try:
                _db.rollback()
                _db.autocommit = True
            except Exception:
                os._exit(1)   # never keep serving a connection that may still hold the fictitious recall
        after = counts()
        left = q("MATCH (r:Recall {id: $id}) RETURN count(r) AS n", {"id": fake})[0]["n"]
        return q, res, {"before": before, "inside_transaction": inside, "after_rollback": after,
                        "fictitious_recall_left": left, "identical": before == after and left == 0}

    with _lock:   # nothing else may run on the connection while the transaction is open
        got = _exec.submit(job).result()
    if got is None:
        raise HTTPException(404, "plant not found")
    q, res, proof = got
    res["recall"]["fictitious"] = True
    return reply(q, plant=code, ingredient=ing, whatif=res, proof=proof,
                 method="CREATE of a fictitious Recall + AT_PLANT (+ CONCERNS_INGREDIENT) in a Relate transaction, "
                        "rings read inside it, ROLLBACK")


from mcp_tools import router as mcp_tools_router; app.include_router(mcp_tools_router)  # food tools over MCP, /tools/mcp
from agent_api import router as agent_router; app.include_router(agent_router)  # recall agent (Claude Code + Relate MCP)
from brands import router as brands_router; app.include_router(brands_router)  # brand pages and recall record, /api/brand(s)
