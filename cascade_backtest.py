"""Recall cascade backtest for Whopakit: is a recall at a food plant followed by more recalls at that same plant than
chance would predict? Time-aware, compared with a size-matched base rate, with bootstrap intervals.

In app.py (one Relate query function, like the allergen backtest):
    import cascade_backtest
    @app.get("/api/recalls/cascade")
    def recall_cascade():
        def go():
            q = Q()
            return reply(q, **cascade_backtest.compute(q))
        return cached(("recall_cascade",), go)

compute() takes the app's Q() (any callable (cypher, params) -> list of dicts) or a relate connection.
CLI: RELATE_TELEMETRY=0 python cascade_backtest.py STORE.rl [-o cascade-backtest.json] [--rappelconso export.json]

Definitions (all dates are RappelConso publication dates, "day d" below):
- A notice TOUCHES a plant when it names the plant's health mark (AT_PLANT) or recalls a barcode made there
  (RECALLS -> Product -MADE_AT->).
- EVENT (a "first" recall): a notice NAMES the plant on day d, and no notice touched the plant in the 180 days before
  (d-180 .. d-1). Only days whose 180-day lookback lies inside the data count (d >= first notice day + 180), so "first"
  never means "first in a dataset that had just started". All notices touching the plant on day d form the trigger.
- CASCADE within W days: at least one notice touches the plant in (d, d+W]. Events with d+W after the last notice day
  of the data are left out for that window (their window is not complete).
- BASE RATE for the same day d: plants of the same country and code type (health mark or packager code) with about
  the same number of products in the graph (within 30%, the rule of the allergen backtest), with no notice touching
  them in d-180 .. d: share with at least one notice in (d, d+W]. Events with fewer than 5 such peers are left out of
  the comparison. Also: every plant of the graph (all-plants baseline), and size-matched plants that did have an
  older notice (more than 180 days before d), to separate "this plant just had a recall" from "this kind of plant
  gets recalls".
- LIFT = cascade rate / base rate, with a 95% interval from a bootstrap that resamples plants (all events of a plant
  together, since they are not independent).
"""
import bisect, collections, datetime, json, math, os, random, re, sys, time, unicodedata

WINDOWS = (30, 90, 180)
HEADLINE_WINDOW = 90
QUIET_DAYS = 180
LAG_DAYS = 7          # "later notice" variant: follow-ups at least 8 days after the first notice
SIZE_TOL = 0.30
MIN_PEERS = 5
BOOT = 2000
SEED = 20261209
N_EXAMPLES = 10

try:  # the app's own brand rules when the module sits next to build.py
    from build import slug, family_of, NOT_A_BRAND
except ImportError:  # standalone fallback, same spirit
    NOT_A_BRAND = {"sans-marque", "sans", "marque-distributeur", "neutre", "divers", "na", "n-a", "nc", "non", "aucune",
                   "aucun", "autre", "autres", "generique", "generic", "no-brand", "unbranded", "none", "inconnu", "vrac"}

    def slug(s):
        s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
        return re.sub(r"[^a-z0-9]+", "-", s).strip("-")

    def family_of(key):
        return key

# hazard of the first notice: its reason (motif) first, then its risk field (risques encourus); first match wins
HAZARDS = [
    ("listeria", r"list[eé]ri"),
    ("salmonella", r"salmonel"),
    ("e_coli", r"\be\.?\s?coli\b|escherichia|\bstec\b|shiga"),
    ("allergen", r"allerg|non (?:d[ée]clar|mentionn|indiqu|signal)|absence (?:de|d.)\s?(?:mention|[ée]tiquetage)"),
    ("foreign_body", r"corps? [ée]trangers?|inertes|morceaux? d|fragments? d|particules? d|[ée]clats? d|bris de verre"
                     r"|pr[ée]sence (?:de |d.)(?:verre|m[ée]tal|plastique|bois|caillou|pierre|insecte|larve)"),
    ("chemical", r"oxyde d.?[ée]thyl|[ée]thyl[eè]ne|pesticid|phytosanit|chimi|aflatox|mycotox|ochratox|histamin"
                 r"|alcalo|m[ée]dicaments? v[ée]t|r[ée]sidus"),
]
HAZARD_KEYS = [k for k, _ in HAZARDS] + ["other"]
SIZE_BANDS = [("1", 1, 1), ("2-4", 2, 4), ("5-19", 5, 19), ("20-99", 20, 99), ("100+", 100, 10 ** 9)]

# only French RappelConso notices that reach the graph by a barcode or a health mark (the v8 rule); the filter is a
# no-op on the v8 store and keeps the module right if European or brand-only notices are added later
RC = ("(r.source IS NULL OR r.source = 'rappelconso') "
      "AND (r.link IS NULL OR NOT r.link IN ['brand_name', 'likely_product'])")
QUERIES = {
    "notices": f"""
MATCH (r:Recall) WHERE {RC}
RETURN r.id AS id, r.date AS date, r.brand AS brand, r.title AS title, r.reason AS reason, r.risk AS risk, r.url AS url""",
    "named": f"""
MATCH (r:Recall)-[:AT_PLANT]->(pl:Plant) WHERE {RC}
RETURN r.id AS id, pl.code AS plant""",
    "barcode": f"""
MATCH (r:Recall)-[:RECALLS]->(:Product)-[:MADE_AT]->(pl:Plant) WHERE {RC}
RETURN DISTINCT r.id AS id, pl.code AS plant""",
    "plants": """
MATCH (pl:Plant)
RETURN pl.code AS code, pl.country AS country, pl.kind AS kind, pl.n_products AS products""",
    "only_recalled": """
MATCH (pl:Plant)<-[:MADE_AT]-(p:Product)
WITH pl, count(p) AS n,
     sum(CASE WHEN EXISTS { MATCH (p)<-[:RECALLS]-(x:Recall) WHERE coalesce(x.status, '') <> 'lifted' } THEN 1 ELSE 0 END) AS rec
WHERE rec = n
RETURN pl.code AS code""",
    "families": f"""
MATCH (r:Recall)-[:RECALLS]->(:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily) WHERE {RC}
RETURN r.id AS id, collect(DISTINCT f.key) AS families""",
}


# ---------------------------------------------------------------- multi-hop views (not used by compute; for the app)
# Plants that make products for the same brand families as this plant, with their recent notices. Two MATCH clauses
# on purpose: in ONE pattern Cypher uses each relationship once, so two products of the same brand (one Brand node,
# one IN_FAMILY edge) would never meet and only multi-brand families (retailers) would link plants. $skip: retailer
# families and 'sans-marque' (build.RETAILERS | {'sans-marque'}), which tie a plant to hundreds of others.
# 15 to 34 ms on the full store (FR-25-155-001, FR-14-752-020); 220 to 280 ms with retailers kept.
NETWORK_QUERY = """
MATCH (pl:Plant {code: $code})<-[:MADE_AT]-(:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
WHERE NOT f.key IN $skip
WITH pl, collect(DISTINCT f) AS fams
UNWIND fams AS f
MATCH (f)<-[:IN_FAMILY]-(:Brand)<-[:HAS_BRAND]-(:Product)-[:MADE_AT]->(other:Plant)
WHERE other <> pl
WITH other, collect(DISTINCT f.name) AS shared
OPTIONAL MATCH (rr:Recall)-[:AT_PLANT]->(other) WHERE rr.date >= $since AND coalesce(rr.status, '') <> 'lifted'
RETURN other.code AS plant, other.country AS country, size(shared) AS shared_families, shared[0..5] AS families,
       count(DISTINCT rr) AS recent_recalls
ORDER BY shared_families DESC, recent_recalls DESC LIMIT 20"""
# Why is this product linked to this recall: the shortest chain over meaningful edges only (an untyped path goes
# through Country via SOLD_IN: "both are sold in France"). 2 hops = same plant (a sister), 3 = the recalled pack's
# plant, 4 or more = a brand link to another plant. 1 to 2 ms.
WHY_QUERY = """
MATCH (r:Recall {id: $rid}), (p:Product {code: $code})
MATCH path = shortestPath((r)-[:AT_PLANT|RECALLS|MADE_AT|HAS_BRAND|IN_FAMILY*..8]-(p))
RETURN [n IN nodes(path) | {kind: labels(n)[0], key: coalesce(n.code, n.id, n.key), name: coalesce(n.name, n.title)}] AS hops,
       [e IN relationships(path) | type(e)] AS rels, length(path) AS hops_n"""

# ---------------------------------------------------------------- loading
def _runner(src):
    if hasattr(src, "execute"):  # a relate connection
        return lambda c, p=None: [{k: r[k] for k in r.keys()} for r in src.execute(c, p or {})]
    return lambda c, p=None: src(c, p or {})


def site_of(code):
    """One physical plant per site. OFF keeps the spacing of each pack, so 'DE-BY-13049' and 'DE-BY13049' are one plant
    split in two graph nodes (build.plant_matcher links a notice to both): they are merged here. French and EMB codes
    are already written one way."""
    if code.startswith(("FR-", "EMB-")):
        return code
    cc, _, rest = code.partition("-")
    return cc + "-" + rest.replace("-", "")


def hazard_of(reason, risk):
    for txt in ((reason or "").lower(), (risk or "").lower()):
        for k, p in HAZARDS:
            if re.search(p, txt):
                return k
    return "other"


BRAND_STOP = {"de", "d", "du", "des", "la", "le", "les", "l", "et", "the", "marque", "brand", "by", "au", "aux", "en"}


def brand_keys(brand, fams):
    """Brands named by a notice, as (family key, word set): its brand field (split on , ; / | +), else the brand
    families of the products it recalls by barcode. Empty = unknown ('sans marque', '/', ...)."""
    out = []
    for part in re.split(r"\s*[,;/|+]\s*", brand or ""):
        k = slug(part)
        if len(k) >= 2 and k not in NOT_A_BRAND:
            out.append((family_of(k), frozenset(k.split("-")) - BRAND_STOP))
    return out or [(f, frozenset(f.split("-")) - BRAND_STOP) for f in fams or []]


def same_brand(a, b):
    """Two brand lists share a brand: same family (Carrefour, Carrefour le Marche) or one name's words inside the
    other's ('U' and 'Systeme U', 'Kukulu' and 'Kukulu Espelette', 'Fromagerie Anjouin' and "Fromagerie d'Anjouin")."""
    return any(x[0] == y[0] or (x[1] and y[1] and (x[1] <= y[1] or y[1] <= x[1])) for x in a for y in b)


def _txt(s):
    """Notice text as shown: no long dashes, even from the data (house rule, like app._clean)."""
    return str(s or "").strip().replace("\u2014", "-").replace("\u2013", "-")


def _day(s):
    return datetime.date.fromisoformat(str(s)[:10]).toordinal()


def _iso(d):
    return datetime.date.fromordinal(d).isoformat()


def load(src):
    """Run the queries once; everything else is plain Python on their rows."""
    q = _runner(src)
    t = time.time()
    rows = {k: q(c) for k, c in QUERIES.items()}
    fams = {r["id"]: r["families"] or [] for r in rows["families"]}
    notices = {}
    for r in rows["notices"]:
        if not r["date"]:
            continue
        notices[r["id"]] = {"id": r["id"], "day": _day(r["date"]), "brand": _txt(r["brand"]),
                            "title": _txt(r["title"]), "reason": _txt(r["reason"]), "url": r["url"] or "",
                            "hazard": hazard_of(r["reason"], r["risk"]),
                            "brands": brand_keys(r["brand"], fams.get(r["id"])),
                            "title_key": slug(r["title"])}
    only_rec = {r["code"] for r in rows["only_recalled"]}
    sites = {}
    for r in rows["plants"]:
        s = sites.setdefault(site_of(r["code"]), {"codes": [], "country": r["country"] or "?", "kinds": set(),
                                                   "n": 0, "only_recalled": True})
        s["codes"].append(r["code"])
        s["kinds"].add(r["kind"] or "approved")
        s["n"] += r["products"] or 0
        s["only_recalled"] &= r["code"] in only_rec
    for s in sites.values():
        s["kind"] = "approved" if "approved" in s["kinds"] else "packager"
        del s["kinds"]
    links = collections.defaultdict(lambda: collections.defaultdict(set))  # site -> notice -> {'mark', 'barcode'}
    for how in ("named", "barcode"):
        for r in rows[how]:
            if r["id"] in notices and site_of(r["plant"]) in sites:
                links[site_of(r["plant"])][r["id"]].add("mark" if how == "named" else "barcode")
    days = [n["day"] for n in notices.values()]
    return {"notices": notices, "sites": sites, "links": links, "first_day": min(days), "cutoff": max(days),
            "rows": {k: len(v) for k, v in rows.items()}, "load_s": round(time.time() - t, 2),
            "split_sites": sum(1 for s in sites.values() if len(s["codes"]) > 1)}


# ---------------------------------------------------------------- intervals (all-plants baseline, exact and fast)
def _qualifying(ds, w, lag, quiet):
    """Days d at which a plant with notice days ds (sorted) is quiet (nothing in d-quiet .. d) and has a notice in
    (d+lag, d+w]: the intersection of its quiet stretches with the union of [x-w, x-lag-1] over its notice days x."""
    qs = [(-10 ** 9 if i == 0 else ds[i - 1] + quiet + 1, ds[i] - 1 if i < len(ds) else 10 ** 9) for i in range(len(ds) + 1)]
    us = []
    for x in ds:
        a, b = x - w, x - lag - 1
        if us and a <= us[-1][1] + 1:
            us[-1] = (us[-1][0], max(us[-1][1], b))
        else:
            us.append((a, b))
    out, i, j = [], 0, 0
    while i < len(qs) and j < len(us):
        a, b = max(qs[i][0], us[j][0]), min(qs[i][1], us[j][1])
        if a <= b:
            out.append((a, b))
        if qs[i][1] < us[j][1]:
            i += 1
        else:
            j += 1
    return out


class _DayCount:
    def __init__(self, lo, hi):
        self.lo, self.diff = lo, [0] * (hi - lo + 3)
        self.acc = None

    def add(self, a, b):
        a, b = max(a, self.lo), min(b, self.lo + len(self.diff) - 3)
        if a <= b:
            self.diff[a - self.lo] += 1
            self.diff[b - self.lo + 1] -= 1

    def at(self, d):
        if self.acc is None:
            self.acc, c = [], 0
            for v in self.diff:
                c += v
                self.acc.append(c)
        return self.acc[d - self.lo]


# ---------------------------------------------------------------- the backtest
def analyse(data, link_mode="mark+barcode", kinds=("approved", "packager"), drop_only_recalled=False,
            single_plant_only=False, size_tol=SIZE_TOL, date_fix=None, boot=BOOT, seed=SEED, details=True):
    t0 = time.time()
    notices, sites = data["notices"], data["sites"]
    first_day, cutoff = data["first_day"], data["cutoff"]
    day_of = {i: (_day(date_fix[i]) if date_fix and i in date_fix else n["day"]) for i, n in notices.items()}
    ok = {s for s, v in sites.items() if v["kind"] in kinds and not (drop_only_recalled and v["only_recalled"])}
    # site -> day -> [(notice, how)]
    touch = {}
    n_sites_of = collections.Counter()
    for s, per in data["links"].items():
        for nid, hows in per.items():
            if "mark" in hows:
                n_sites_of[nid] += 1
    for s, per in data["links"].items():
        if s not in ok:
            continue
        byday = collections.defaultdict(list)
        for nid, hows in per.items():
            if link_mode == "mark" and "mark" not in hows:
                continue
            byday[day_of[nid]].append((nid, "mark" if "mark" in hows else "barcode"))
        if byday:
            touch[s] = byday
    D = {s: sorted(b) for s, b in touch.items()}

    # ---- events
    events, n_left_trunc, n_busy = [], 0, 0
    for s, ds in D.items():
        for i, d in enumerate(ds):
            trig = touch[s][d]
            if not any(h == "mark" for _, h in trig):
                continue
            if i > 0 and ds[i - 1] >= d - QUIET_DAYS:
                n_busy += 1
                continue
            if d - QUIET_DAYS < first_day:
                n_left_trunc += 1
                continue
            if single_plant_only and any(n_sites_of[nid] > 1 for nid, h in trig if h == "mark"):
                continue
            named = [nid for nid, h in trig if h == "mark"]
            hz = {notices[nid]["hazard"] for nid in named}
            v = sites[s]
            events.append({"site": s, "day": d, "country": v["country"], "kind": v["kind"], "n": v["n"],
                           "band": next(b for b, lo, hi in SIZE_BANDS if lo <= v["n"] <= hi),
                           "year": _iso(d)[:4], "hazard": next(k for k in HAZARD_KEYS if k in hz),
                           "trigger": [nid for nid, _ in trig],
                           "brands": [b for nid, _ in trig for b in notices[nid]["brands"]],
                           "titles": {notices[nid]["title_key"] for nid, _ in trig} - {""},
                           "multi_plant": any(n_sites_of[nid] > 1 for nid in named)})

    # ---- outcomes of each event
    for e in events:
        ds, d = D[e["site"]], e["day"]
        i = bisect.bisect_right(ds, d)
        fu = [(x, nid, how) for x in ds[i:bisect.bisect_right(ds, d + max(WINDOWS))] for nid, how in touch[e["site"]][x]]
        e["follow"] = fu
        e["out"] = {}
        for w in WINDOWS:
            if d + w > cutoff:
                continue
            f = [x for x in fu if x[0] <= d + w]
            dedup = [x for x in f if notices[x[1]]["title_key"] not in e["titles"]]
            same = [same_brand(notices[x[1]]["brands"], e["brands"]) for x in f]
            sister = [x for x, sm in zip(f, same) if notices[x[1]]["brands"] and e["brands"] and not sm]
            e["out"][w] = {"any": int(bool(f)), "dedup": int(bool(dedup)), "lag": int(any(x[0] > d + LAG_DAYS for x in f)),
                           "sister": int(bool(sister)), "same_brand_only": int(bool(f) and all(same)),
                           "unknown": int(bool(f) and not sister and not all(same))}

    # ---- size-matched base rate (same country and code type, products within +-size_tol, quiet in d-180 .. d)
    pools = collections.defaultdict(list)
    for s in ok:
        v = sites[s]
        pools[(v["country"], v["kind"])].append((v["n"], s))
    sizes, act_n, act_s = {}, {}, {}
    for k, lst in pools.items():
        lst.sort()
        sizes[k] = [n for n, _ in lst]
        act = [(n, s) for n, s in lst if s in D]
        act_n[k], act_s[k] = [n for n, _ in act], [s for _, s in act]
    for e in events:
        k, n, d = (e["country"], e["kind"]), e["n"], e["day"]
        lo, hi = max(1, n * (1 - size_tol)), max(n * (1 + size_tol), n + 1)
        quiet = bisect.bisect_right(sizes[k], hi) - bisect.bisect_left(sizes[k], lo)
        num, numl, hden, hnum = dict.fromkeys(WINDOWS, 0), dict.fromkeys(WINDOWS, 0), 0, dict.fromkeys(WINDOWS, 0)
        for j in range(bisect.bisect_left(act_n[k], lo), bisect.bisect_right(act_n[k], hi)):
            ds = D[act_s[k][j]]
            i = bisect.bisect_left(ds, d - QUIET_DAYS)
            if i < len(ds) and ds[i] <= d:  # touched in d-180 .. d (the event's own plant always is)
                quiet -= 1
                continue
            hist = i > 0
            hden += hist
            if i == len(ds):
                continue
            il = bisect.bisect_right(ds, d + LAG_DAYS, i)
            for w in WINDOWS:
                if ds[i] <= d + w:
                    num[w] += 1
                    hnum[w] += hist
                if il < len(ds) and ds[il] <= d + w:
                    numl[w] += 1
        e["peers"], e["hist_peers"] = quiet, hden
        e["base"] = {w: num[w] / quiet for w in WINDOWS} if quiet >= MIN_PEERS else None
        e["base_lag"] = {w: numl[w] / quiet for w in WINDOWS} if quiet >= MIN_PEERS else None
        e["base_hist"] = {w: hnum[w] / hden for w in WINDOWS} if hden >= MIN_PEERS else None

    # ---- all-plants baseline: every plant of the graph quiet on day d
    lo_day, hi_day = first_day - 400, cutoff + 400
    notq = _DayCount(lo_day, hi_day)
    qual = {(w, lag): _DayCount(lo_day, hi_day) for w in WINDOWS for lag in (0, LAG_DAYS)}
    for s, ds in D.items():
        last = None
        for x in ds:  # merged [x, x+quiet] stretches
            if last and x <= last[1] + 1:
                last = (last[0], x + QUIET_DAYS)
            else:
                if last:
                    notq.add(*last)
                last = (x, x + QUIET_DAYS)
        notq.add(*last)
        for (w, lag), dc in qual.items():
            for a, b in _qualifying(ds, w, lag, QUIET_DAYS):
                dc.add(a, b)
    n_ok = len(ok)
    for e in events:
        den = n_ok - notq.at(e["day"])
        e["base_all"] = {w: qual[(w, 0)].at(e["day"]) / den for w in WINDOWS}
        e["base_all_lag"] = {w: qual[(w, LAG_DAYS)].at(e["day"]) / den for w in WINDOWS}

    # ---- comparisons and bootstrap (plants resampled, all their events together)
    universe = sorted({e["site"] for e in events})
    pos = {s: i for i, s in enumerate(universe)}
    comps = {}

    def comp(name, w, sel, outcome, base):
        n, k, b = [0] * len(universe), [0] * len(universe), [0.0] * len(universe)
        for e in events:
            if w in e["out"] and sel(e) and base(e) is not None:
                i = pos[e["site"]]
                n[i] += 1
                k[i] += e["out"][w][outcome]
                b[i] += base(e)[w]
        comps[name] = (n, k, b)

    for w in WINDOWS:
        allw = lambda e: True
        comp(f"size_{w}", w, allw, "any", lambda e: e["base"])
        comp(f"all_{w}", w, allw, "any", lambda e: e["base_all"])
        comp(f"hist_{w}", w, allw, "any", lambda e: e["base_hist"])
        comp(f"lag_{w}", w, allw, "lag", lambda e: e["base_lag"])
        comp(f"dedup_{w}", w, allw, "dedup", lambda e: e["base"])
        comp(f"sister_{w}", w, allw, "sister", lambda e: e["base"])
    hw = HEADLINE_WINDOW
    if details:
        for h in HAZARD_KEYS:
            comp(f"hz_{h}", hw, lambda e, h=h: e["hazard"] == h, "any", lambda e: e["base"])
        for b, _, _ in SIZE_BANDS:
            comp(f"band_{b}", hw, lambda e, b=b: e["band"] == b, "any", lambda e: e["base"])
        for y in sorted({e["year"] for e in events}):
            comp(f"year_{y}", hw, lambda e, y=y: e["year"] == y, "any", lambda e: e["base"])
        for kd in ("approved", "packager"):
            comp(f"kind_{kd}", hw, lambda e, kd=kd: e["kind"] == kd, "any", lambda e: e["base"])

    rng = random.Random(seed)
    draws = {name: ([], [], []) for name in comps}
    idx = range(len(universe))
    for _ in range(boot):
        sel = rng.choices(idx, k=len(universe))
        for name, (n, k, b) in comps.items():
            sn = sum(map(n.__getitem__, sel))
            if not sn:
                continue
            sk, sb = sum(map(k.__getitem__, sel)), sum(map(b.__getitem__, sel))
            r = draws[name]
            r[0].append(sk / sn)
            r[1].append(sb / sn)
            r[2].append(sk / sb if sb else math.inf)

    def pct(xs, p):
        xs = sorted(xs)
        return xs[min(len(xs) - 1, max(0, int(round(p * (len(xs) - 1)))))] if xs else None

    def summary(name):
        n, k, b = (sum(x) for x in comps[name])
        dr = draws[name]
        ci = lambda xs: [r3(pct(xs, 0.025)), r3(pct(xs, 0.975))] if len(xs) > 20 else None
        return {"events": n, "cascades": k, "expected_at_base": round(b, 1),
                "rate": r3(k / n) if n else None, "rate_ci": ci(dr[0]),
                "base": r3(b / n) if n else None, "base_ci": ci(dr[1]),
                "lift": r2(k / b) if b else None, "lift_ci": [r2(pct(dr[2], .025)), r2(pct(dr[2], .975))] if len(dr[2]) > 20 else None,
                "plants": sum(1 for x in comps[name][0] if x)}

    out = {"params": {"link_mode": link_mode, "kinds": list(kinds), "drop_only_recalled": drop_only_recalled,
                      "single_plant_only": single_plant_only, "size_tol": size_tol, "quiet_days": QUIET_DAYS,
                      "windows": list(WINDOWS), "lag_days": LAG_DAYS, "min_peers": MIN_PEERS, "bootstrap": boot,
                      "seed": seed, "date_fix": len(date_fix or {})}}
    win = []
    for w in WINDOWS:
        evw = [e for e in events if w in e["out"]]
        win.append({"window_days": w, "events_complete": len(evw),
                    "events_incomplete": len(events) - len(evw),
                    "events_without_peers": sum(1 for e in evw if e["base"] is None),
                    "rate_all_events": r3(sum(e["out"][w]["any"] for e in evw) / len(evw)) if evw else None,
                    "mean_quiet_peers": round(sum(e["peers"] for e in evw if e["base"]) / max(1, sum(1 for e in evw if e["base"])), 1),
                    "size_matched": summary(f"size_{w}"), "all_plants": summary(f"all_{w}"),
                    "size_matched_with_older_recall": summary(f"hist_{w}"),
                    "later_notices_only": summary(f"lag_{w}"), "without_reissues": summary(f"dedup_{w}"),
                    "other_brand": summary(f"sister_{w}")})
    out["windows"] = win
    out["headline"] = dict(next(x for x in win if x["window_days"] == hw)["size_matched"], window_days=hw)
    out["events"] = {"total": len(events), "left_out_lookback_before_data": n_left_trunc,
                     "notices_not_after_quiet_period": n_busy,
                     "trigger_day_with_several_notices": sum(1 for e in events if len(e["trigger"]) > 1),
                     "trigger_naming_several_plants": sum(1 for e in events if e["multi_plant"]),
                     "plants": len(universe), "plants_in_pool": n_ok}
    if details:
        out["by_hazard"] = [dict(summary(f"hz_{h}"), k=h) for h in HAZARD_KEYS]
        out["by_size"] = [dict(summary(f"band_{b}"), k=b) for b, _, _ in SIZE_BANDS]
        out["by_year"] = [dict(summary(f"year_{y}"), k=y) for y in sorted({e["year"] for e in events})]
        out["by_kind"] = [dict(summary(f"kind_{k}"), k=k) for k in ("approved", "packager")]
        out["other_brand"] = _sister_block(events, notices, hw)
        out["examples"] = _examples(events, notices, sites, hw, day_of)
    out["compute_s"] = round(time.time() - t0, 2)
    return out


def r3(x):
    return None if x is None or x == math.inf else round(x, 3)


def r2(x):
    return None if x is None or x == math.inf else round(x, 2)


def _sister_block(events, notices, w):
    """Q5: in cascades, does the later notice name ANOTHER brand than the first one (other brands, same plant)?"""
    cas = [e for e in events if w in e["out"] and e["out"][w]["any"] and e["base"] is not None]  # the headline's events
    fu = [(e, x) for e in cas for x in e["follow"] if x[0] <= e["day"] + w]
    known = [(e, x) for e, x in fu if e["brands"] and notices[x[1]]["brands"]]
    other = [(e, x) for e, x in known if not same_brand(notices[x[1]]["brands"], e["brands"])]
    return {"window_days": w, "cascades": len(cas),
            "cascades_with_other_brand": sum(e["out"][w]["sister"] for e in cas),
            "cascades_same_brand_only": sum(e["out"][w]["same_brand_only"] for e in cas),
            "cascades_brand_unknown": sum(e["out"][w]["unknown"] for e in cas),
            "share_with_other_brand": r3(sum(e["out"][w]["sister"] for e in cas) / len(cas)) if cas else None,
            "later_notices": len(fu), "later_notices_brand_known": len(known),
            "later_notices_other_brand": len(other),
            "share_of_later_notices_other_brand": r3(len(other) / len(known)) if known else None,
            "later_notices_by_barcode_only": sum(1 for _, x in fu if x[2] == "barcode")}


def _examples(events, notices, sites, w, day_of):
    """Ten cascades to show, one per plant, other-brand ones first: five where the next notice came within a week (the
    same problem reaching other brands' packs), five where it came weeks later (a new notice after a lull)."""
    cas = [e for e in events if w in e["out"] and e["out"][w]["any"]]
    later = lambda e: [x for x in e["follow"] if x[0] <= e["day"] + w]
    key = lambda e: (-e["out"][w]["sister"], -len({b[0] for x in later(e) for b in notices[x[1]]["brands"]}), -e["day"])
    note = lambda nid: {"id": nid, "date": _iso(day_of[nid]), "brand": notices[nid]["brand"],
                        "hazard": notices[nid]["hazard"], "reason": notices[nid]["reason"][:140], "url": notices[nid]["url"]}
    picked, seen = [], set()
    for kind, test in (("within_a_week", lambda e: later(e)[0][0] <= e["day"] + LAG_DAYS),
                       ("weeks_later", lambda e: later(e)[0][0] > e["day"] + LAG_DAYS)):
        years, n = collections.Counter(), 0
        for e in sorted((e for e in cas if test(e)), key=key):
            if e["site"] in seen or years[e["year"]] >= 2:
                continue
            seen.add(e["site"])
            years[e["year"]] += 1
            n += 1
            lt = later(e)
            picked.append({"kind": kind, "plant": e["site"], "plant_codes": sites[e["site"]]["codes"],
                           "country": e["country"], "products": e["n"], "first_date": _iso(e["day"]), "hazard": e["hazard"],
                           "first": [note(nid) for nid in e["trigger"][:6]], "first_total": len(e["trigger"]),
                           "later": [dict(note(nid), days_after=x - e["day"], link=how) for x, nid, how in lt[:12]],
                           "later_total": len(lt), "other_brand": bool(e["out"][w]["sister"]),
                           "base_rate_same_size": r3(e["base"][w]) if e["base"] else None})
            if n >= N_EXAMPLES // 2:
                break
    return picked


def _summary(res):
    """Five plain-English lines with round numbers, for the app or a pitch."""
    h, ob = res["headline"], res.get("other_brand") or {}
    w = {x["window_days"]: x for x in res["windows"]}[h["window_days"]]
    hist, lag = w["size_matched_with_older_recall"], w["later_notices_only"]
    pc = lambda x: f"{round(100 * x)}%" if x >= 0.095 else f"{round(100 * x, 1):g}%"
    return [
        f"After a recall notice names a food plant (following six quiet months), another notice touches the same plant "
        f"within {h['window_days']} days in {pc(h['rate'])} of cases ({h['cascades']} of {h['events']}, French RappelConso "
        f"{res['data']['first_date'][:4]}-{res['data']['last_date'][:4]}).",
        f"Plants of the same size and country, quiet on the same day, get one in {pc(h['base'])} of cases: a plant that "
        f"just had a recall is about {round(h['lift'])} times more likely to get another one (95% interval "
        f"{h['lift_ci'][0]:.0f} to {h['lift_ci'][1]:.0f}).",
        f"Against similar plants that also had a recall in the past, the gap is still about {round(hist['lift'])} times; "
        f"counting only notices more than a week later, about {round(lag['lift'])} times.",
        f"In {pc(ob.get('share_with_other_brand') or 0)} of these follow-ups, the later notice names another brand than "
        f"the first one: other brands, same plant.",
        "A lead, not a prediction: most plants with a recall get no other one, and plant size and brands come from "
        "today's Open Food Facts data."]


METHOD = (
    "Notices: French RappelConso recall notices since April 2021 that reach the graph by a barcode or a health mark; the "
    "export keeps the latest version of each notice (one per numero_fiche) and its publication date. A notice touches a "
    "plant when it names the plant's health mark or recalls a barcode made there. A 'first' recall is a notice naming a "
    "plant after 180 days without any notice touching that plant (only days whose 180-day lookback lies inside the data "
    "count). A cascade is at least one more notice touching the plant within 30, 90 or 180 days after; events whose "
    "window runs past the last day of the data are left out. Base rate: on the same day, plants of the same country "
    "and code type with about as many products in the graph (within 30%), with no notice in the previous 180 days: "
    "the share that got a notice in the same window. Lift = cascade rate / base rate; 95% intervals from 2,000 "
    "bootstrap resamples of plants. Only what was published before each day is used to pick events; plant size and "
    "brands come from today's Open Food Facts snapshot. A lead, not a prediction.")


def compute(src, date_fix=None, sensitivity=True, boot=BOOT):
    """The full backtest: headline, windows, breakdowns, other-brand cascades, examples, robustness checks, method and
    the exact Cypher. `src` is the app's Q() (or any (cypher, params) -> rows callable) or a relate connection."""
    t = time.time()
    data = load(src)
    res = analyse(data, date_fix=date_fix, boot=boot)
    if sensitivity:
        sens = [("health marks only (no barcode links)", dict(link_mode="mark")),
                ("approved plants only (no packager codes)", dict(kinds=("approved",))),
                ("without plants known only by recalled products", dict(drop_only_recalled=True)),
                ("first notices naming a single plant", dict(single_plant_only=True)),
                ("size within 15%", dict(size_tol=0.15)), ("size within 50%", dict(size_tol=0.5))]
        res["robustness"] = []
        for label, kw in sens:
            r = analyse(data, date_fix=date_fix, boot=min(boot, 500), details=False, **kw)
            h = r["headline"]
            res["robustness"].append({"k": label, **{x: h[x] for x in ("events", "cascades", "rate", "base", "lift", "lift_ci")}})
    res["data"] = {"notices": len(data["notices"]), "first_date": _iso(data["first_day"]), "last_date": _iso(data["cutoff"]),
                   "plants": len(data["sites"]), "plant_nodes_merged": data["split_sites"],
                   "plants_known_only_by_recalled_products": sum(1 for s in data["sites"].values() if s["only_recalled"]),
                   "packager_sites": sum(1 for s in data["sites"].values() if s["kind"] == "packager"),
                   "query_rows": data["rows"], "query_s": data["load_s"]}
    res["summary"] = _summary(res)
    res["method"] = METHOD
    res["queries"] = [{"k": k, "cypher": c.strip()} for k, c in QUERIES.items()]
    res["runtime_s"] = round(time.time() - t, 2)
    return res


def version_dates(path, ids):
    """CLI only: RappelConso export -> {notice id: earliest plausible first publication} for notices updated in several
    versions (numero_version >= 2): their stored date is the LATEST version's; the first one was published in the month
    of their numero_fiche (YYYY-MM-NNNN) at the earliest. Used as a robustness check, not in the headline."""
    fix, n_multi = {}, 0
    for r in json.load(open(path, encoding="utf-8")):
        rid = str(r.get("id"))
        if rid not in ids or (r.get("numero_version") or 0) < 2:
            continue
        n_multi += 1
        start = (r.get("numero_fiche") or "")[:7] + "-01"
        if re.fullmatch(r"\d{4}-\d{2}-01", start) and start < (r.get("date_publication") or "")[:10]:
            fix[rid] = start
    return fix, n_multi


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("store")
    ap.add_argument("-o", "--out", default="cascade-backtest.json")
    ap.add_argument("--rappelconso", help="raw RappelConso export, for the notice-version robustness check")
    ap.add_argument("--boot", type=int, default=BOOT)
    a = ap.parse_args(argv)
    os.environ.setdefault("RELATE_TELEMETRY", "0")
    import relate
    db = relate.connect(a.store)
    t = time.time()
    res = compute(db, boot=a.boot)
    if a.rappelconso:
        data = load(db)
        fix, n_multi = version_dates(a.rappelconso, set(data["notices"]))
        r = analyse(data, date_fix=fix, boot=min(a.boot, 500), details=False)
        h = r["headline"]
        res.setdefault("robustness", []).append(
            {"k": f"updated notices dated at the start of their fiche month ({len(fix)} of {n_multi} updated notices moved)",
             **{x: h[x] for x in ("events", "cascades", "rate", "base", "lift", "lift_ci")}})
        res["data"]["notices_with_several_versions"] = n_multi
    res["runtime_s"] = round(time.time() - t, 2)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=list)
    h = res["headline"]
    print(f"{h['window_days']} days: {h['cascades']}/{h['events']} = {h['rate']} vs base {h['base']} "
          f"-> lift {h['lift']} {h['lift_ci']} | runtime {res['runtime_s']}s -> {a.out}")


if __name__ == "__main__":
    main()
