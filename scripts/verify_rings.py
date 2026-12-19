"""Separate recount of the rings table of scripts/rings_backtest.py, written apart from it: its own Cypher queries, its
own event detection, episodes as union-find components (instead of growth to a fixed point), base rates by scanning
every site of the size range one by one (sets of busy, hit and older sites per day, instead of counters and a cache),
ring 2 counted from the recalled products only (category totals minus the products recalled on or before day d,
instead of sorted lists per category), its own bootstrap loop. Plain Python, no numpy. It shares only the written
definitions: the hazard regex and the title slug of cascade_backtest.py (imported), the lot-number rule, the
constants (180 quiet days, +-30% size, 5 peers, 90-day window) and the seeds, so that the intervals can match too.

Usage, read only (the store is opened with relate.connect(read_only=True)):
  RELATE_TELEMETRY=0 python scripts/verify_rings.py store/sameplant.rl rings.json -o verify-rings.json \\
      [--off-created off-created.tsv.gz] [--boot 2000]
rings.json is the output of scripts/rings_backtest.py on the same store (optional: without it, the numbers are only
computed). Every compared number must be identical (expected counts within 0.006, since rings_backtest.py sums
per-event values rounded to 0.001). Exit code 0 when they all are, 1 otherwise. About 20 seconds on the full store.

Ring 2 per episode, contaminants (the headline): the episode is made of notices that concern the ingredient, so the
controls (same category, without it) would keep the same outbreak through other ingredients. "wave_symmetric" takes
out, for every product, the episode's notices and every notice with the trigger's hazard published between the first
and last day of the episode; "other_hazard_only" keeps only recalls for another hazard than the trigger's.
"""
import argparse, bisect, collections, datetime, gzip, hashlib, json, os, random, re, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("RELATE_TELEMETRY", "0")
from cascade_backtest import hazard_of, slug  # noqa: E402  (definitions only)

QUIET, W, HORIZON, TOL, MINP = 180, 90, 180, 0.30, 5
SEED_R1, SEED = 20261209, 20261210
BOOT = 2000
RC = ("(r.source IS NULL OR r.source = 'rappelconso') "
      "AND (r.link IS NULL OR NOT r.link IN ['brand_name', 'likely_product'])")
R2_VARIANTS = ("all", "episode_7_days", "episode_30_days", "same_cause", "wave_symmetric", "other_hazard_only")
FAR = 10 ** 9


def day(s):
    return datetime.date.fromisoformat(str(s)[:10]).toordinal()


def lots_of(s):
    toks = set(re.findall(r"[a-z0-9]{4,}", (s or "").lower()))
    return {t for t in toks if re.search(r"\d", t) and not re.fullmatch(r"(19|20)\d\d", t) and not t.startswith("emb")}


def site(code):
    if code.startswith("FR-") or code.startswith("EMB-"):
        return code
    head, rest = code.split("-", 1) if "-" in code else (code, "")
    return head + "-" + rest.replace("-", "")


def linked(a, b, gap, full=True):
    if a["hz"] == b["hz"] and abs(a["day"] - b["day"]) <= gap:
        return True
    return full and (bool(a["lots"] & b["lots"]) or (a["title"] != "" and a["title"] == b["title"]))


def component(meta, seeds, cands, gap, full=True):
    """Union-find over seeds + candidates; returns the members of the seeds' component."""
    nodes = sorted(set(seeds) | set(cands))
    parent = {n: n for n in nodes}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    seeds = sorted(seeds)
    for s in seeds[1:]:
        union(seeds[0], s)
    for i in range(len(nodes)):
        for j in range(i + 1, len(nodes)):
            if linked(meta[nodes[i]], meta[nodes[j]], gap, full):
                union(nodes[i], nodes[j])
    root = find(seeds[0])
    return {n for n in nodes if find(n) == root}


def pctl(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, max(0, int(round(p * (len(xs) - 1)))))] if xs else None


def r2(x):
    return None if x is None else round(x, 2)


def boot_ci(units, universe, seed, boot):
    """units: (cluster, observed, expected, ...); universe: the sorted cluster list the draws index into."""
    pos = {c: i for i, c in enumerate(universe)}
    k, b = [0.0] * len(universe), [0.0] * len(universe)
    for u in units:
        k[pos[u[0]]] += u[1]
        b[pos[u[0]]] += u[2]
    rng = random.Random(seed)
    lifts = []
    for _ in range(boot):
        dr = rng.choices(range(len(universe)), k=len(universe))
        sb = sum(b[i] for i in dr)
        if sb > 0:
            lifts.append(sum(k[i] for i in dr) / sb)
    return [r2(pctl(lifts, .025)), r2(pctl(lifts, .975))] if len(lifts) > 20 else None


def block(units, universe, seed, boot):
    """units: (cluster, observed 0/1, expected rate, event key, control plants, control plants with a notice)."""
    O, E = sum(u[1] for u in units), sum(u[2] for u in units)
    return {"units": len(units), "events": len({u[3] for u in units}), "observed": O, "expected": round(E, 2),
            "lift": round(O / E, 2) if E else None, "lift_ci": boot_ci(units, universe, seed, boot),
            "controls": sum(u[4] for u in units), "controls_with_a_notice": sum(u[5] for u in units)}


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def recount(db, boot, off_path=None):
    q = lambda c: [{k: r[k] for k in r.keys()} for r in db.execute(c, {})]
    out = {}
    t0 = time.time()

    # ------------------------------------------------------------------ rings 1 and 3: data
    meta = {}
    for r in q(f"MATCH (r:Recall) WHERE {RC} RETURN r.id AS id, r.date AS date, r.title AS title, r.reason AS reason, "
               f"r.risk AS risk, r.lots AS lots"):
        if r["date"]:
            meta[r["id"]] = {"day": day(r["date"]), "hz": hazard_of(r["reason"], r["risk"]), "lots": lots_of(r["lots"]),
                             "title": slug(r["title"])}
    plants = q("MATCH (pl:Plant) RETURN pl.code AS code, pl.country AS country, pl.kind AS kind, pl.n_products AS n")
    S = {}
    for r in plants:
        s = S.setdefault(site(r["code"]), {"country": r["country"] or "?", "kinds": set(), "n": 0})
        s["kinds"].add(r["kind"] or "approved")
        s["n"] += r["n"] or 0
    pools = collections.defaultdict(list)  # (country, code type) -> [(products, site)] sorted
    for s, v in S.items():
        v["ck"] = (v["country"], "approved" if "approved" in v["kinds"] else "packager")
        pools[v["ck"]].append((v["n"], s))
    for k in pools:
        pools[k].sort()
    pool_n = {k: [n for n, _ in v] for k, v in pools.items()}
    touch = collections.defaultdict(lambda: collections.defaultdict(set))  # site -> notice -> hows
    for r in q(f"MATCH (r:Recall)-[:AT_PLANT]->(pl:Plant) WHERE {RC} RETURN r.id AS id, pl.code AS plant"):
        if r["id"] in meta and site(r["plant"]) in S:
            touch[site(r["plant"])][r["id"]].add("mark")
    bc_pairs = set()
    for r in q(f"MATCH (r:Recall)-[:RECALLS]->(p:Product)-[:MADE_AT]->(pl:Plant) WHERE {RC} "
               f"RETURN r.id AS id, p.code AS code, pl.code AS plant"):
        if r["id"] in meta and site(r["plant"]) in S:
            touch[site(r["plant"])][r["id"]].add("barcode")
            bc_pairs.add((r["id"], r["code"], site(r["plant"])))
    first_day = min((m["day"] for m in meta.values()), default=None)
    cutoff = max((m["day"] for m in meta.values()), default=None)
    days_of = {s: sorted({meta[n]["day"] for n in per}) for s, per in touch.items()}
    state = {}

    def day_state(d):  # sites touched in d-180 .. d, in (d, d+90], before d-180
        if d not in state:
            busy, hit, old = set(), set(), set()
            for s, ds in days_of.items():
                for x in ds:
                    if d - QUIET <= x <= d:
                        busy.add(s)
                    elif d < x <= d + W:
                        hit.add(s)
                    elif x < d - QUIET:
                        old.add(s)
            state[d] = (busy, hit, old)
        return state[d]

    def rates(s, d, excl=frozenset()):
        """Every site of s's country and code type with about as many products, quiet on day d, outside excl:
        (rate, plants, plants with a notice) for all of them, and the same for those with an older notice."""
        busy, hit, old = day_state(d)
        n, k = S[s]["n"], S[s]["ck"]
        lo, hi = max(1, n * (1 - TOL)), max(n * (1 + TOL), n + 1)
        a, b = bisect.bisect_left(pool_n[k], lo), bisect.bisect_right(pool_n[k], hi)
        den = num = oden = onum = 0
        for _, x in pools[k][a:b]:
            if x in excl or x in busy:
                continue
            den += 1
            num += x in hit
            if x in old:
                oden += 1
                onum += x in hit
        return ((num / den, den, num) if den >= MINP else None), ((onum / oden, oden, onum) if oden >= MINP else None)

    def touched(s, a, b):
        return any(a <= x <= b for x in days_of.get(s, ()))

    # ------------------------------------------------------------------ ring 1
    events = []
    for s, per in touch.items():
        byday = collections.defaultdict(list)
        for n, hows in per.items():
            byday[meta[n]["day"]].append((n, hows))
        ds = sorted(byday)
        for i, d in enumerate(ds):
            if not any("mark" in h for _, h in byday[d]):
                continue
            if i > 0 and ds[i - 1] >= d - QUIET:
                continue
            if d - QUIET < first_day:
                continue
            events.append({"site": s, "day": d, "seeds": [n for n, _ in byday[d]]})
    print("ring 1 events:", len(events), flush=True)
    RULES = {"raw": None, "ep7": (7, True), "ep30": (30, True), "ep7h": (7, False)}
    u1 = {k: [] for k in RULES}
    u1_old = {k: [] for k in RULES}
    for e in events:
        s, d = e["site"], e["day"]
        if d + W > cutoff:
            continue
        later = [n for n in touch[s] if d < meta[n]["day"] <= d + HORIZON]
        in_w = [n for n in later if meta[n]["day"] <= d + W]
        size, older = rates(s, d)
        for k, rule in RULES.items():
            ep = set() if rule is None else component(meta, e["seeds"], later, *rule)
            o = int(any(n not in ep for n in in_w))
            if size is not None:
                u1[k].append((s, o, size[0], (s, d), size[1], size[2]))
            if older is not None:
                u1_old[k].append((s, o, older[0], (s, d), older[1], older[2]))
    uni1 = sorted({e["site"] for e in events}, key=str)
    out["ring1"] = {k: block(u1[k], uni1, SEED_R1, boot) for k in RULES}
    out["ring1_conservative"] = {k: block(u1_old[k], uni1, SEED_R1, boot) for k in RULES}
    print("ring 1 done", round(time.time() - t0), "s", flush=True)

    # ------------------------------------------------------------------ ring 3
    grp = collections.defaultdict(set)
    for r in q("MATCH (pl:Plant)-[:OPERATED_BY]->(c:Company) RETURN pl.code AS plant, c.group_id AS g"):
        if site(r["plant"]) in S:
            grp[site(r["plant"])].add(r["g"])
    group_of = {s: next(iter(g)) for s, g in grp.items() if len(g) == 1}
    members = collections.defaultdict(set)
    for s, g in group_of.items():
        members[g].add(s)
    G_arr = {g: frozenset(m) for g, m in members.items() if len(m) >= 2}
    u3 = {k: [] for k in RULES}
    u3_like = {k: [] for k in RULES}
    glevel = {"raw": [0, 0.0, 0], "ep7": [0, 0.0, 0]}
    uni3 = set()
    for e in events:
        U, d = e["site"], e["day"]
        g = group_of.get(U)
        if g not in G_arr:
            continue
        cands = [n for x in members[g] for n in touch.get(x, {}) if d <= meta[n]["day"] <= d + HORIZON]
        eps = {k: (set() if r is None else component(meta, e["seeds"], cands, *r)) for k, r in RULES.items()}
        any_hit = {"raw": 0, "ep7": 0}
        prod, npairs = 1.0, 0
        for V in sorted(members[g] - {U}):
            if touched(V, d - QUIET, d):
                continue
            uni3.add(g)
            if d + W > cutoff:
                continue
            size, older = rates(V, d, excl=G_arr[g])
            hist = touched(V, -FAR, d - QUIET - 1)
            in_w = [n for n in touch.get(V, {}) if d < meta[n]["day"] <= d + W]
            for k in RULES:
                o = int(any(n not in eps[k] for n in in_w))
                if size is not None:
                    u3[k].append((g, o, size[0], (U, d), size[1], size[2]))
                    if k in any_hit:
                        any_hit[k] = max(any_hit[k], o)
                if hist and older is not None:
                    u3_like[k].append((g, o, older[0], (U, d), older[1], older[2]))
            if size is not None:
                prod *= 1 - size[0]
                npairs += 1
        if npairs:
            for k in glevel:
                glevel[k][0] += any_hit[k]
                glevel[k][1] += 1 - prod
                glevel[k][2] += 1
    uni3 = sorted(uni3, key=str)
    out["ring3"] = {k: block(u3[k], uni3, SEED, boot) for k in RULES}
    out["ring3_conservative_like_for_like"] = {k: block(u3_like[k], uni3, SEED, boot) for k in RULES}
    out["ring3_group_level"] = {k: {"events": v[2], "events_with_another_site_recalled": v[0], "expected": round(v[1], 2),
                                    "lift": round(v[0] / v[1], 2) if v[1] else None} for k, v in glevel.items()}
    print("ring 3 done", round(time.time() - t0), "s", flush=True)

    # ------------------------------------------------------------------ OFF created_t before the notice
    if off_path:
        created = {}
        with gzip.open(off_path, "rt", encoding="utf-8") as f:
            next(f)
            for line in f:
                c, ts = (line.rstrip("\n").split("\t") + ["", ""])[:2]
                if ts.isdigit():
                    created[c] = datetime.datetime.fromtimestamp(int(ts), datetime.timezone.utc).date().toordinal()
        prod_pairs = {(n, c) for n, c, _ in bc_pairs}
        known = sum(1 for n, c in prod_pairs if created.get(c, FAR) < meta[n]["day"])
        bc_only = [(n, s) for s, per in touch.items() for n, h in per.items() if h == {"barcode"}]
        codes_of = collections.defaultdict(set)
        for n, c, s in bc_pairs:
            codes_of[(n, s)].add(c)
        bo_known = sum(1 for n, s in bc_only if any(created.get(c, FAR) < meta[n]["day"] for c in codes_of[(n, s)]))
        nlinks = sum(len(per) for per in touch.values())
        out["as_of_off"] = {"recalled_products_made_at_a_plant": len(prod_pairs), "recalled_products_known_before": known,
                            "share_recalled_products_known_before": round(known / len(prod_pairs), 3) if prod_pairs else None,
                            "links_total": nlinks, "links_barcode_only": len(bc_only),
                            "links_barcode_only_known_before": bo_known,
                            "share_links_by_health_mark": round((nlinks - len(bc_only)) / nlinks, 3) if nlinks else None}

    # ------------------------------------------------------------------ ring 2 (strict graph)
    out["ring2"] = ring2(q, boot)
    print("ring 2 done", round(time.time() - t0), "s", flush=True)
    return out


def ring2(q, boot):
    notices = q("MATCH (r:Recall) WHERE r.date IS NOT NULL AND r.date <> '' AND coalesce(r.status, '') <> 'lifted' "
                "RETURN r.id AS id, r.date AS date, r.lots AS lots, r.title AS title, r.reason AS reason, r.risk AS risk")
    meta = {r["id"]: {"day": day(r["date"]), "hz": hazard_of(r["reason"], r["risk"]), "lots": lots_of(r["lots"]),
                      "title": slug(r["title"] or "")} for r in notices}
    recalls = [r for r in q("MATCH (r:Recall)-[:RECALLS]->(p:Product) RETURN r.id AS id, p.code AS code") if r["id"] in meta]
    named = [r for r in q("MATCH (r:Recall)-[c:CONCERNS_INGREDIENT]->(i:Ingredient) WHERE c.confidence >= 0.6 "
                          "RETURN r.id AS id, i.id AS ing, c.agent AS agent") if r["id"] in meta]
    has = q("MATCH (p:Product)-[:HAS_INGREDIENT]->(i:Ingredient) RETURN p.code AS code, i.id AS ing")
    isa = q("MATCH (a:Ingredient)-[:IS_A]->(b:Ingredient) RETURN a.id AS a, b.id AS b")
    cats = q("MATCH (p:Product) WHERE p.category IS NOT NULL AND p.category <> '' RETURN p.code AS code, p.category AS cat")
    first = {}
    month = collections.Counter()
    by_notice = collections.defaultdict(set)
    for r in recalls:
        d = meta[r["id"]]["day"]
        first[r["code"]] = min(first.get(r["code"], FAR), d)
        month[datetime.date.fromordinal(d).isoformat()[:7]] += 1
        by_notice[r["id"]].add(r["code"])
    full_months = sorted(m for m, c in month.items() if c >= 10)
    start = day(full_months[0] + "-01") if full_months else None
    last = max((m["day"] for m in meta.values()), default=None)
    kids = collections.defaultdict(set)  # parent -> children (IS_A reversed)
    for r in isa:
        kids[r["b"]].add(r["a"])
    ing_of = collections.defaultdict(set)
    for r in has:
        ing_of[r["ing"]].add(r["code"])

    def holders(i):  # products listing i or anything below it
        seen, stack, found = {i}, [i], set()
        while stack:
            x = stack.pop()
            found |= ing_of.get(x, set())
            for y in kids.get(x, ()):
                if y not in seen:
                    seen.add(y)
                    stack.append(y)
        return found
    cat = {}
    for r in cats:
        if r["cat"] and r["cat"].strip():
            cat[r["code"]] = r["cat"].strip()
    cat_total = collections.Counter(cat.values())
    recalled = [(f, c, cat[c]) for c, f in first.items() if c in cat]  # never-recalled products are always "alive"
    rec_days = sorted((meta[n]["day"], n) for n in by_notice)
    naming = collections.defaultdict(lambda: collections.defaultdict(set))
    names_ing = collections.defaultdict(set)
    for r in named:
        fam = "allergen" if r["agent"] == "undeclared_allergen" else "contaminant"
        naming[(fam, r["ing"])][meta[r["id"]]["day"]].add(r["id"])
        names_ing[r["ing"]].add(r["id"])
    H, HT = {}, {}
    res = {}
    for lb in (60, 90):
        evs = []
        for (fam, ing), byday in naming.items():
            if start is None or ing in ("en:spice", "en:herb", "en:flour"):
                continue
            if ing not in H:
                H[ing] = holders(ing)
                HT[ing] = collections.Counter(cat[c] for c in H[ing] if c in cat)
            if not H[ing]:
                continue
            ds = sorted(byday)
            for j, d in enumerate(ds):
                if j > 0 and d - ds[j - 1] <= 90:
                    continue
                if d < start + lb or d + W > last:
                    continue
                evs.append((d, fam, ing))
        per = {v: [] for v in R2_VARIANTS}
        for d, fam, ing in sorted(evs):
            hold = H[ing]
            seeds = naming[(fam, ing)][d]
            pool = {n for x, n in rec_days if d <= x <= d + W} | {n for n in names_ing[ing] if d <= meta[n]["day"] <= d + W}
            cands = {n for n in pool if n in names_ing[ing] or any(c in hold for c in by_notice.get(n, ()))}
            trig_hz = {meta[n]["hz"] for n in seeds}
            ep7 = component(meta, seeds, cands, 7)
            ep_first, ep_last = min(meta[n]["day"] for n in ep7), max(meta[n]["day"] for n in ep7)
            in_window = [n for x, n in rec_days if d < x <= d + W]
            same_hz = {n for n in in_window if meta[n]["hz"] in trig_hz}
            excl = {"episode_7_days": ep7, "episode_30_days": component(meta, seeds, cands, 30),
                    "same_cause": {n for n in cands if meta[n]["hz"] in trig_hz},
                    "wave_symmetric": ep7 | {n for n in same_hz if ep_first <= meta[n]["day"] <= ep_last},
                    "other_hazard_only": same_hz}
            dead, dead_x = collections.Counter(), collections.Counter()  # recalled on or before d: out of both sides
            for f, c, k in recalled:
                if f <= d:
                    dead[k] += 1
                    if c in hold:
                        dead_x[k] += 1
            cats_ok = []
            for k in sorted(HT[ing]):
                e_el = HT[ing][k] - dead_x[k]
                c_el = cat_total[k] - dead[k] - e_el
                if e_el >= 1 and c_el >= 20:
                    cats_ok.append((k, e_el, c_el))
            if not cats_ok:
                continue
            for v in per:
                if v == "all":
                    hits = {c for f, c, k in recalled if d < f <= d + W}
                else:
                    hits = set()
                    for x, n in rec_days:
                        if d < x <= d + W and n not in excl[v]:
                            hits |= {c for c in by_notice[n] if c in cat and first[c] > d}
                h_all = collections.Counter(cat[c] for c in hits)
                h_x = collections.Counter(cat[c] for c in hits if c in hold)
                O = E = N = CE = CH = 0
                for k, e_el, c_el in cats_ok:
                    c_hit = h_all[k] - h_x[k]
                    N += e_el
                    O += h_x[k]
                    E += e_el * c_hit / c_el
                    CE += c_el
                    CH += c_hit
                per[v].append({"fam": fam, "ing": ing, "followed": N, "observed": O, "expected": round(E, 3),
                               "controls": CE, "controls_recalled": CH})
        res[f"lookback_{lb}"] = {}
        for fam in ("contaminant", "allergen"):
            res[f"lookback_{lb}"][fam] = {}
            for v, rows in per.items():
                rows = [r for r in rows if r["fam"] == fam]
                by = collections.defaultdict(lambda: [0.0, 0.0])
                for r in rows:
                    by[r["ing"]][0] += r["observed"]
                    by[r["ing"]][1] += r["expected"]
                keys = sorted(by)
                rng = random.Random(SEED)
                lifts = []
                for _ in range(boot):
                    pick = rng.choices(keys, k=len(keys))
                    o, x = sum(by[k][0] for k in pick), sum(by[k][1] for k in pick)
                    if x > 0:
                        lifts.append(o / x)
                O, E = sum(r["observed"] for r in rows), sum(r["expected"] for r in rows)
                res[f"lookback_{lb}"][fam][v] = {
                    "events": len(rows), "followed": sum(r["followed"] for r in rows), "observed": O, "expected": round(E, 2),
                    "controls": sum(r["controls"] for r in rows), "controls_recalled": sum(r["controls_recalled"] for r in rows),
                    "lift": round(O / E, 2) if E else None,
                    "lift_ci": [r2(pctl(lifts, .025)), r2(pctl(lifts, .975))] if len(lifts) > 20 else None}
    return res


# ---------------------------------------------------------------------- the table, from this script's own numbers
TABLE = {  # row -> label and its three cells (every notice, one per episode, conservative per episode)
    "ring1_same_plant": ("1. Same plant", lambda o: (o["ring1"]["raw"], o["ring1"]["ep7"], o["ring1_conservative"]["ep7"])),
    "ring2_contaminant": ("2. Same ingredient, contaminants",
                          lambda o: (o["ring2"]["lookback_60"]["contaminant"]["all"],
                                     o["ring2"]["lookback_60"]["contaminant"]["wave_symmetric"],
                                     o["ring2"]["lookback_90"]["contaminant"]["wave_symmetric"])),
    "ring2_allergen": ("2. Same ingredient, undeclared allergens",
                       lambda o: (o["ring2"]["lookback_60"]["allergen"]["all"],
                                  o["ring2"]["lookback_60"]["allergen"]["episode_7_days"],
                                  o["ring2"]["lookback_90"]["allergen"]["episode_7_days"])),
    "ring3_same_group": ("3. Same group", lambda o: (o["ring3"]["raw"], o["ring3"]["ep7"],
                                                     o["ring3_conservative_like_for_like"]["ep7"])),
}
COLUMNS = ("every_notice", "one_per_episode", "conservative_per_episode")


def table(o):
    rows = {}
    for key, (label, cells) in TABLE.items():
        row = {"label": label}
        for col, b in zip(COLUMNS, cells(o)):
            ring2 = key.startswith("ring2")
            row[col] = {"lift": b["lift"], "lift_ci": b["lift_ci"], "observed": b["observed"], "expected": b["expected"],
                        "units": b["followed" if ring2 else "units"], "events": b["events"], "controls": b["controls"],
                        "controls_with_a_notice": b["controls_recalled" if ring2 else "controls_with_a_notice"]}
        rows[key] = row
    return {"window_days": W, "columns": list(COLUMNS), "rows": rows}


# ---------------------------------------------------------------------- comparison with rings_backtest.py
def same_value(k, v, rv):
    if isinstance(v, (list, tuple)) or isinstance(rv, (list, tuple)):
        return v is not None and rv is not None and list(v) == list(rv)
    if v is None or rv is None:
        return v is None and rv is None
    if k == "expected":
        return abs(v - rv) < 0.006
    return v == rv


def compare(out, R):
    s = R["summary"]
    m1 = {"raw": "raw", "ep7": "episodes_7_days", "ep30": "episodes_30_days"}
    checks = []
    for k, sk in m1.items():
        checks.append((f"ring 1 {k}", out["ring1"][k], s["ring1_same_plant"][sk]))
        checks.append((f"ring 1 conservative {k}", out["ring1_conservative"][k], s["ring1_same_plant"]["conservative_" + sk]))
        checks.append((f"ring 3 {k}", out["ring3"][k], s["ring3_same_group"][sk]))
        checks.append((f"ring 3 like-for-like {k}", out["ring3_conservative_like_for_like"][k],
                       s["ring3_same_group"]["conservative_" + sk]))
    checks.append(("ring 1 ep7 hazard only", out["ring1"]["ep7h"], R["ring1"]["episodes"]["chained_7_days_hazard_only"]["size_matched"]))
    checks.append(("ring 3 ep7 hazard only", out["ring3"]["ep7h"], R["ring3"]["episodes"]["chained_7_days_hazard_only"]["size_matched"]))
    if "group_level_raw" in s["ring3_same_group"]:
        checks.append(("ring 3 group level raw", out["ring3_group_level"]["raw"], s["ring3_same_group"]["group_level_raw"]))
        checks.append(("ring 3 group level ep7", out["ring3_group_level"]["ep7"], s["ring3_same_group"]["group_level_episodes_7_days"]))
    for lb in (60, 90):
        for fam in ("contaminant", "allergen"):
            for v in R2_VARIANTS:
                checks.append((f"ring 2 {fam} lookback {lb} {v}", out["ring2"][f"lookback_{lb}"][fam][v],
                               R["ring2"]["strict_graph"][f"lookback_{lb}"][fam][v]))
    if "as_of_off" in out and R.get("as_of_off"):
        checks.append(("OFF created before the notice", out["as_of_off"], R["as_of_off"]["links"]))
    mine_t, ref_t = table(out), R["table"]
    for key in TABLE:
        for col in COLUMNS:
            checks.append((f"table {key} {col}", mine_t["rows"][key][col], ref_t["rows"][key][col]))
    lines, bad = [], 0
    for name, mine, ref in checks:
        diffs = [f"{k}: {v} vs {ref[k]}" for k, v in mine.items() if k in ref and not same_value(k, v, ref[k])]
        compared = sum(1 for k in mine if k in ref)
        shown = {k: mine[k] for k in ("units", "events", "observed", "expected", "lift", "lift_ci",
                                      "share_recalled_products_known_before") if k in mine}
        lines.append(f"{'OK  ' if not diffs else 'DIFF'} {name:46s} {shown}" + (f"  <-- {diffs}" if diffs else ""))
        bad += bool(diffs)
        if not compared:
            lines[-1] += "  (nothing to compare)"
    return {"checks": len(checks), "identical": len(checks) - bad, "differences": bad, "lines": lines}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("store", help="the store rings_backtest.py read (opened read only)")
    ap.add_argument("reference", nargs="?", help="the JSON written by scripts/rings_backtest.py on the same store")
    ap.add_argument("-o", "--out", default="verify-rings.json")
    ap.add_argument("--off-created", default=None, help="Open Food Facts code, created_t (gzip TSV), for the 'as of' share")
    ap.add_argument("--boot", type=int, default=None, help="bootstrap draws (default: the reference's, else 2000)")
    a = ap.parse_args(argv)
    import relate
    t0 = time.time()
    REF = json.load(open(a.reference, encoding="utf-8")) if a.reference else None
    boot = a.boot or (REF["params"]["bootstrap"] if REF else BOOT)
    store_sha = sha(a.store)
    db = relate.connect(a.store, read_only=True)
    try:
        out = recount(db, boot, a.off_created)
    finally:
        db.close()
    res = {"generated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "store": {"file": os.path.basename(a.store), "bytes": os.path.getsize(a.store), "sha256": store_sha,
                     "opened": "read_only=True"},
           "command": " ".join(["RELATE_TELEMETRY=0", "python", "scripts/verify_rings.py", os.path.basename(a.store)]
                               + ([os.path.basename(a.reference)] if a.reference else [])
                               + ["-o", os.path.basename(a.out)]
                               + (["--off-created", os.path.basename(a.off_created)] if a.off_created else [])
                               + (["--boot", str(a.boot)] if a.boot else [])),
           "params": {"quiet_days": QUIET, "window_days": W, "episode_horizon_days": HORIZON, "size_tol": TOL,
                      "min_peers": MINP, "bootstrap": boot, "seed_ring1": SEED_R1, "seed": SEED},
           "table": table(out), **out}
    if REF:
        res["reference"] = {"file": os.path.basename(a.reference), "generated": REF.get("generated"),
                            "store_sha256": REF["store"]["sha256"]}
        if REF["store"]["sha256"] != store_sha:
            print("warning: the reference was computed on another store (sha256 differs)")
        cmp_ = compare(out, REF)
        cmp_["same_store"] = REF["store"]["sha256"] == store_sha
        res["comparison"] = cmp_
        print("\n".join(cmp_["lines"]))
    res["seconds"] = round(time.time() - t0, 1)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=list)
    if REF:
        c = res["comparison"]
        ok = not c["differences"] and c["same_store"]
        print(f"\n{'IDENTICAL' if ok else str(c['differences']) + ' DIFFERENCES'}: {c['identical']} of {c['checks']} checks"
              f" ({res['seconds']} s) -> {a.out}")
        sys.exit(0 if ok else 1)
    print(f"done ({res['seconds']} s) -> {a.out}")


if __name__ == "__main__":
    main()
