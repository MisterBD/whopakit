"""Whopakit rings backtest: how strong is each ring around a recall, measured on past official notices.

One command recomputes the table of the three rings (every notice, one per episode, conservative, with their
denominators) on the store given as argument:

  RELATE_TELEMETRY=0 python scripts/rings_backtest.py store/sameplant.rl -o rings.json \
      [--off-created off-created.tsv.gz] [--edges recall_ingredient.jsonl] [--boot 2000]

The store is opened with relate.connect(read_only=True), which leaves it byte for byte unchanged; the other files are
only read. Writes only the -o file: key "table" is the table of docs/BACKTESTS.md, key "summary" every variant behind
it. scripts/verify_rings.py recomputes the same numbers with separate code. About 30 seconds and 1.5 GB of memory on
the full store.

Ring 1 (same plant): the reference module cascade_backtest.py is rerun as is, then recomputed here with the same
  definitions to add raw counts, episode-deduplicated follow-ups and "as of" Open Food Facts links.
Ring 3 (same industrial group): built on the SAME events, notices and plant sites as ring 1.
Ring 2 (same ingredient): recomputed from its written definitions on the graph as stored (CONCERNS_INGREDIENT,
  HAS_INGREDIENT, IS_A); --edges adds the original recall -> ingredient edge file (with inferred edges), if you have it.
--off-created: code, created_t, last_modified_t (gzip TSV) of every Open Food Facts product with a packaging code, cut
  from the Open Food Facts CSV export used by the build (ODbL); without it, the "as of" blocks are left out.

RING 3 DEFINITIONS (all dates are publication dates, "day d"):
- Group of a plant: Plant -[:OPERATED_BY]-> Company, and the Company's group_id (top of its PART_OF chain, or the
  company itself when it has no parent). Plant codes are merged into physical sites exactly like ring 1
  (cascade_backtest.site_of); a site whose codes point to two different groups is left out (counted).
- Ring 3 of a site U: every OTHER site whose operator has the same group_id. It includes the sites run by the same
  legal entity as U (PART_OF*0, 4 hops) as well as the sites run by sister companies (6 to 8 hops), because that is
  what the app's ring 3 lists; both parts are also measured apart ("same_company" and "other_company").
- EVENT: exactly ring 1's events (a notice names U's health mark on day d, no notice touched U in d-180 .. d-1, the
  180-day lookback inside the data), kept when U belongs to a group with at least one other site and the window is
  complete (d + W <= last notice day).
- OTHER SITES COUNTED for an event: the group's other sites with no notice touching them in d-180 .. d. A site named
  by the trigger notice itself, or touched the same day, is NOT counted (it is part of the first recall, not a
  follow-up); a site with a recent notice is not counted either (same quiet rule as ring 1's controls).
- OUTCOME: at least one notice touches that site (health mark or barcode, ring 1's rule) in (d, d+W], W = 30, 90, 180.
- EXPECTED (headline): for each counted site V, the share of sites of V's country and code type with about as many
  products (within 30%), quiet on day d and OUTSIDE U's group, that got a notice in the same window (ring 1's base
  rate, min 5 peers). Variants: controls that also belong to a group of 2+ sites (another group); controls that had
  an older notice (before d-180), ring 1's conservative control; each site's own rate on all its quiet days
  (self-controlled, conservative since it includes the days after group recalls).
- LIFT = observed / expected over all (event, site) pairs; 95% interval from a bootstrap that resamples GROUPS (all
  events and sites of a group together, since they are not independent). Group size is handled three ways: per-site
  matching, an event-weighted lift (each event weighs 1 whatever the number of sites in its group), and a
  group-level lift ("at least one other site gets a notice" against 1 - prod(1 - expected_i)).

EPISODES (asked by an outside review): notices of one episode count once, and a follow-up must belong to ANOTHER
episode. Two notices are in the same episode when they share a hazard (cascade_backtest.hazard_of) and were published
at most 7 days apart (chained), or share a lot number, or recall the same product (same title, a reissue). Ring 1:
the episode grows from the trigger notices over the plant's later notices. Ring 3: it grows over the notices of every
site of the group. Ring 2: over the notices that concern the same ingredient (they name it, or recall a product that
lists it), plus a stricter "same cause" reading where no notice of the trigger's hazard that concerns the ingredient
counts as a follow-up. A 30-day chaining is reported as a check. Rings 1 and 3: controls are quiet on day d, so their
next notice always opens a new episode and their rate does not change.

RING 2, THE WAVE ON BOTH SIDES (the per-episode headline for contaminants, key "wave_symmetric"): the notices of a
ring 2 episode are by construction the ones that concern the ingredient, so removing them trims the products that list
it much more than their controls (same OFF category, without it), which keep the same outbreak through other
ingredients (the 2021 ethylene oxide wave). "wave_symmetric" also removes, for every product, the notices with the
trigger's hazard published inside the episode's span (first to last day of its notices): a later recall must open
another episode on both sides. "other_hazard_only" counts, on both sides, only recalls for another hazard than the
trigger's (symmetric by construction, a floor).

AS OF: every product to plant link (MADE_AT), plant size and ingredient list comes from today's Open Food Facts
snapshot: the backtest is a reconstruction after the fact, not a prediction made at the time. The "as_of_off" blocks
keep a barcode link only when the product was already in OFF (created_t) before the notice was published, and ring 2
only follows products already in OFF on day d. created_t dates the product page, not the packaging code field, so
even this is an upper bound of what was known.
"""
import argparse, bisect, collections, datetime, gzip, hashlib, json, math, os, random, re, sys, time, unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the repository: cascade_backtest.py sits there
sys.path.insert(0, ROOT)
import cascade_backtest as cb  # noqa: E402  (ring 1 reference, read only)

WINDOWS = (30, 90, 180)
HW = 90
QUIET = cb.QUIET_DAYS
LAG = cb.LAG_DAYS
SIZE_TOL = cb.SIZE_TOL
MIN_PEERS = cb.MIN_PEERS
BOOT = 2000
SEED = 20261210
# episode rules: name -> (chaining days, what links two notices). "full": same hazard within the gap, same lot or
# same product title (the rule asked for); "hazard": same hazard within the gap only (no lot, no title)
EP_RULES = {"ep7": (7, "full"), "ep30": (30, "full"), "ep7h": (7, "hazard")}
EP_LABEL = {"ep7": "chained_7_days", "ep30": "chained_30_days", "ep7h": "chained_7_days_hazard_only"}
INF = 10 ** 9
GROUP_BANDS = [("2", 2, 2), ("3-5", 3, 5), ("6-19", 6, 19), ("20+", 20, 10 ** 9)]

GROUP_QUERY = """
MATCH (pl:Plant)-[:OPERATED_BY]->(c:Company)
RETURN pl.code AS plant, pl.town AS town, c.id AS company, c.group_id AS grp, c.group_name AS group_name"""
LOTS_QUERY = "MATCH (r:Recall) RETURN r.id AS id, r.lots AS lots, r.title AS title"
BARCODE_PRODUCTS_QUERY = f"""
MATCH (r:Recall)-[:RECALLS]->(p:Product)-[:MADE_AT]->(pl:Plant) WHERE {cb.RC}
RETURN r.id AS id, p.code AS code, pl.code AS plant"""
MADE_AT_QUERY = "MATCH (p:Product)-[:MADE_AT]->(pl:Plant) RETURN p.code AS code, pl.code AS plant"
# what the app walks for one recall (ring 3 of recall $rid): kept here as the documented path, not run by the backtest
RING3_PATH = """
MATCH (r:Recall {id: $rid})-[:AT_PLANT]->(u:Plant)-[:OPERATED_BY]->(:Company)-[:PART_OF*0..4]->(g:Company)
WHERE NOT (g)-[:PART_OF]->()
MATCH (g)<-[:PART_OF*0..4]-(:Company)<-[:OPERATED_BY]-(v:Plant) WHERE v <> u
RETURN g.name AS grp, collect(DISTINCT v.code) AS other_plants"""


def r2(x):
    return None if x is None or x == math.inf or x != x else round(x, 2)


def r3(x):
    return None if x is None or x == math.inf or x != x else round(x, 3)


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, max(0, int(round(p * (len(xs) - 1)))))] if xs else None


def norm_town(t):
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    t = re.sub(r"\bcedex\b.*$", "", t)
    return re.sub(r"[^a-z]+", " ", t).strip()


def lot_tokens(s):
    """Lot numbers named by a notice: tokens of 4+ letters or digits holding a digit, without years and packaging
    codes ('tous les lots' and sale dates give nothing)."""
    out = set()
    for t in re.findall(r"[a-z0-9]{4,}", (s or "").lower()):
        if any(c.isdigit() for c in t) and not re.fullmatch(r"(19|20)\d\d", t) and not t.startswith("emb"):
            out.add(t)
    return frozenset(out)


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def runner(db):
    return lambda c, p=None: [{k: r[k] for k in r.keys()} for r in db.execute(c, p or {})]


def iso(d):
    return datetime.date.fromordinal(d).isoformat()


def load_created(path):
    """OFF code -> day (ordinal, UTC) the product page was created."""
    if not path:
        return None
    if not os.path.exists(path):
        sys.exit(f"--off-created: no such file: {path}")
    out = {}
    with gzip.open(path, "rt", encoding="utf-8") as f:
        next(f)
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 2 and p[1].isdigit():
                out[p[0]] = datetime.datetime.fromtimestamp(int(p[1]), datetime.timezone.utc).date().toordinal()
                if len(p) >= 3 and p[2].isdigit():
                    MODIFIED[p[0]] = datetime.datetime.fromtimestamp(int(p[2]), datetime.timezone.utc).date().toordinal()
    return out


MODIFIED = {}  # OFF code -> day of the last edit of the product page (filled by load_created)


# ====================================================================== ring 1 (reference, rerun)
def ring1_reference(db, boot):
    t = time.time()
    r = cb.compute(db, sensitivity=False, boot=boot)
    h = r["headline"]
    w = {x["window_days"]: x for x in r["windows"]}[HW]
    keep = ("events", "cascades", "expected_at_base", "rate", "base", "lift", "lift_ci", "plants")
    return {"headline": {k: h[k] for k in keep}, "conservative_older_recall": {k: w["size_matched_with_older_recall"][k] for k in keep},
            "later_notices_only": {k: w["later_notices_only"][k] for k in keep},
            "without_reissues": {k: w["without_reissues"][k] for k in keep},
            "events_total": r["events"]["total"], "data": r["data"], "seconds": round(time.time() - t, 1),
            "module": "cascade_backtest.py", "module_sha256": sha(os.path.join(ROOT, "cascade_backtest.py"))}


# ====================================================================== loading
def load_all(db):
    q = runner(db)
    data = cb.load(db)  # ring 1's notices, sites (merged plant codes) and notice -> site links
    extra = {r["id"]: r for r in q(LOTS_QUERY)}
    for nid, n in data["notices"].items():
        n["lots"] = lot_tokens((extra.get(nid) or {}).get("lots"))
    rows = q(GROUP_QUERY)
    site_groups, site_companies, site_town, gname = (collections.defaultdict(set), collections.defaultdict(set), {}, {})
    for r in rows:
        s = cb.site_of(r["plant"])
        if s not in data["sites"]:
            continue
        site_groups[s].add(r["grp"])
        site_companies[s].add(r["company"])
        gname[r["grp"]] = r["group_name"] or r["grp"]
        if r["town"]:
            site_town[s] = (data["sites"][s]["country"], norm_town(r["town"]))
    ambiguous = {s for s, g in site_groups.items() if len(g) > 1}
    group_of = {s: next(iter(g)) for s, g in site_groups.items() if s not in ambiguous}
    members = collections.defaultdict(set)
    for s, g in group_of.items():
        members[g].add(s)
    for s in data["sites"]:  # French codes: same commune code (FR-DD-CCC) as a town fallback
        if s not in site_town and s.startswith("FR-") and s.count("-") == 3:
            site_town[s] = ("FR", "insee:" + s[3:9])
    bp = collections.defaultdict(set)
    for r in q(BARCODE_PRODUCTS_QUERY):
        bp[(r["id"], cb.site_of(r["plant"]))].add(r["code"])
    site_products = collections.defaultdict(set)
    for r in q(MADE_AT_QUERY):
        site_products[cb.site_of(r["plant"])].add(r["code"])
    data["barcode_products"], data["site_products"] = bp, site_products
    return data, {"group_of": group_of, "members": members, "companies": site_companies, "town": site_town,
                  "name": gname, "ambiguous_sites": len(ambiguous), "operator_rows": len(rows)}


# ====================================================================== episodes
def same_episode(x, y, gap):
    return ((x["hazard"] == y["hazard"] and abs(x["day"] - y["day"]) <= gap) or bool(x["lots"] & y["lots"])
            or (x["title_key"] and x["title_key"] == y["title_key"]))


def same_hazard_only(x, y, gap):
    return x["hazard"] == y["hazard"] and abs(x["day"] - y["day"]) <= gap


LINKS = {"full": same_episode, "hazard": same_hazard_only}


def episode(notices, seed, cands, gap, link=same_episode):
    """Notices of the trigger's episode: the seed, grown (chained, to a fixed point) over the candidate notices."""
    ep = set(seed)
    rest = sorted((c for c in cands if c not in ep), key=lambda c: notices[c]["day"])
    grew = True
    while grew and rest:
        grew = False
        for c in list(rest):
            if any(link(notices[c], notices[m], gap) for m in ep):
                ep.add(c)
                rest.remove(c)
                grew = True
    return ep


# ====================================================================== as of Open Food Facts
def as_of_off(data, created):
    """Same data, but a barcode link counts only if one of its products was in OFF before the notice day."""
    notices = data["notices"]
    links2 = collections.defaultdict(dict)
    st = collections.Counter()
    for s, per in data["links"].items():
        for nid, hows in per.items():
            d = notices[nid]["day"]
            h2 = {"mark"} & hows
            if "barcode" in hows:
                codes = data["barcode_products"].get((nid, s), set())
                ok = any(created.get(c, INF) < d for c in codes)
                st["links_with_barcode"] += 1
                st["links_with_barcode_known_before"] += ok
                if "mark" not in hows:
                    st["links_barcode_only"] += 1
                    st["links_barcode_only_known_before"] += ok
                if ok:
                    h2.add("barcode")
            else:
                st["links_mark_only"] += 1
            if h2:
                links2[s][nid] = h2
    pairs = {(nid, c) for (nid, s), codes in data["barcode_products"].items() if nid in notices for c in codes}
    st["recalled_products_made_at_a_plant"] = len(pairs)
    st["recalled_products_known_before"] = sum(1 for nid, c in pairs if created.get(c, INF) < notices[nid]["day"])
    st["recalled_products_missing_from_off_dump"] = sum(1 for nid, c in pairs if c not in created)
    # sure lower bound: the page was last edited before the notice, so its packaging code was already there
    st["recalled_products_page_unchanged_since_before_notice"] = sum(1 for nid, c in pairs if MODIFIED.get(c, INF) < notices[nid]["day"])
    st["links_total"] = sum(len(v) for v in data["links"].values())
    out = {k: v for k, v in st.items()}
    out["share_barcode_only_links_known_before"] = r3(st["links_barcode_only_known_before"] / st["links_barcode_only"]) if st["links_barcode_only"] else None
    out["share_recalled_products_known_before"] = r3(st["recalled_products_known_before"] / len(pairs)) if pairs else None
    out["share_recalled_products_page_unchanged_since_before_notice"] = (
        r3(st["recalled_products_page_unchanged_since_before_notice"] / len(pairs)) if pairs else None)
    out["share_links_by_health_mark"] = (r3((st["links_total"] - st["links_barcode_only"]) / st["links_total"])
                                         if st["links_total"] else None)
    return dict(data, links=links2), out


# ====================================================================== rings 1 and 3, one machinery
def make_block(units, boot, seed):
    clusters = sorted({u["cluster"] for u in units}, key=str)
    pos = {c: i for i, c in enumerate(clusters)}
    rng = random.Random(seed)
    draws = [rng.choices(range(len(clusters)), k=len(clusters)) for _ in range(boot)]
    L = len(clusters)

    def block(sel=lambda u: True, w=HW, outcome="any", base_key="size", weight="unit"):
        """Observed / expected over the selected units, cluster bootstrap; weight='event': each event weighs 1.
        Also the raw control counts behind the expected rate (controls counted once per unit)."""
        k, b, n = [0.0] * L, [0.0] * L, [0.0] * L
        nunits, nev, ncl, raw_hit, raw_den = 0, set(), set(), 0, 0
        by_event = collections.defaultdict(list)
        for u in units:
            if w not in u["out"] or not sel(u):
                continue
            if base_key == "own":
                bv, raw = u["own"][w], None
            else:
                bb = u["base"][base_key]
                bv, raw = (bb[w] if bb else None), u["base"]["raw"].get(base_key)
            if bv is None:
                continue
            by_event[id(u["e"])].append((u, bv, raw))
        for evu in by_event.values():
            m = len(evu) if weight == "event" else 1
            for u, bv, raw in evu:
                i = pos[u["cluster"]]
                k[i] += u["out"][w][outcome] / m
                b[i] += bv / m
                n[i] += 1 / m
                nunits += 1
                nev.add(id(u["e"]))
                ncl.add(u["cluster"])
                if raw:
                    raw_hit += raw[0][w]
                    raw_den += raw[1]
        K, B, N = sum(k), sum(b), sum(n)
        lifts = []
        for dr in draws:
            sk, sb = sum(k[i] for i in dr), sum(b[i] for i in dr)
            if sb > 0:
                lifts.append(sk / sb)
        res = {"units": nunits, "events": len(nev), "clusters": len(ncl), "observed": round(K, 2), "expected": round(B, 2),
               "rate": r3(K / N) if N else None, "base": r3(B / N) if N else None, "lift": r2(K / B) if B else None,
               "lift_ci": [r2(pct(lifts, .025)), r2(pct(lifts, .975))] if len(lifts) > 20 else None}
        if base_key != "own":  # the pooled control comparisons behind the expected rate (none for a site's own rate)
            res.update(controls=raw_den, controls_with_a_notice=raw_hit, controls_rate=r3(raw_hit / raw_den) if raw_den else None)
        return res

    block.pos, block.draws = pos, draws
    return block


def cascades(data, G, boot, seed=SEED, full=True, created=None):
    t0 = time.time()
    notices, sites, first_day, cutoff = data["notices"], data["sites"], data["first_day"], data["cutoff"]
    group_of, members = G["group_of"], G["members"]
    multi = {g for g, m in members.items() if len(m) >= 2}
    in_multi = {s for s in group_of if group_of[s] in multi}

    touch = {}  # site -> day -> [(notice, how)], ring 1's rule (health mark or barcode), both code types
    for s, per in data["links"].items():
        byday = collections.defaultdict(list)
        for nid, hows in per.items():
            byday[notices[nid]["day"]].append((nid, "mark" if "mark" in hows else "barcode"))
        if byday:
            touch[s] = byday
    D = {s: sorted(b) for s, b in touch.items()}

    events = []  # ring 1's events, replicated (checked against cascade_backtest in main)
    for s, ds in D.items():
        for i, d in enumerate(ds):
            trig = touch[s][d]
            if not any(h == "mark" for _, h in trig) or (i > 0 and ds[i - 1] >= d - QUIET) or d - QUIET < first_day:
                continue
            hz = {notices[nid]["hazard"] for nid, h in trig if h == "mark"}
            g = group_of.get(s)
            events.append({"site": s, "day": d, "group": g if g in multi else None, "trigger": [nid for nid, _ in trig],
                           "hazard": next(k for k in cb.HAZARD_KEYS if k in hz),
                           "brands": [b for nid, _ in trig for b in notices[nid]["brands"]],
                           "titles": {notices[nid]["title_key"] for nid, _ in trig} - {""},
                           "complete": {w: d + w <= cutoff for w in WINDOWS}})

    pools_all, pools_multi, act = collections.defaultdict(list), collections.defaultdict(list), collections.defaultdict(list)
    for s, v in sites.items():
        k = (v["country"], v["kind"])
        pools_all[k].append(v["n"])
        if s in in_multi:
            pools_multi[k].append(v["n"])
        if s in D:
            act[k].append((v["n"], s))
    for dct in (pools_all, pools_multi, act):
        for k in dct:
            dct[k].sort()
    act_n = {k: [n for n, _ in v] for k, v in act.items()}
    cache = {}

    def base(v_site, d, g):
        """Ring 1's size-matched base rate for site v_site on day d; g: a group whose sites are never controls."""
        v = sites[v_site]
        k, n = (v["country"], v["kind"]), v["n"]
        key = (k, n, d, g)
        if key in cache:
            return cache[key]
        lo, hi = max(1, n * (1 - SIZE_TOL)), max(n * (1 + SIZE_TOL), n + 1)
        inr = lambda arr: bisect.bisect_right(arr, hi) - bisect.bisect_left(arr, lo)
        den_a, den_b = inr(pools_all.get(k, [])), inr(pools_multi.get(k, []))
        if g is not None:
            for s in members[g]:
                vs = sites[s]
                if (vs["country"], vs["kind"]) == k and lo <= vs["n"] <= hi:
                    den_a -= 1
                    den_b -= 1
        num_a, num_b, num_l, num_h = [dict.fromkeys(WINDOWS, 0) for _ in range(4)]
        den_h = 0
        an, as_ = act_n.get(k, []), act.get(k, [])
        for j in range(bisect.bisect_left(an, lo), bisect.bisect_right(an, hi)):
            s = as_[j][1]
            if g is not None and group_of.get(s) == g:
                continue
            ds = D[s]
            i = bisect.bisect_left(ds, d - QUIET)
            if i < len(ds) and ds[i] <= d:  # not quiet (the event's own plant always is): out of every denominator
                den_a -= 1
                den_b -= s in in_multi
                continue
            hist = i > 0
            den_h += hist
            if i == len(ds):
                continue
            il = bisect.bisect_right(ds, d + LAG, i)
            for w in WINDOWS:
                if ds[i] <= d + w:
                    num_a[w] += 1
                    num_b[w] += s in in_multi
                    num_h[w] += hist
                if il < len(ds) and ds[il] <= d + w:
                    num_l[w] += 1
        ok = lambda den: den >= MIN_PEERS
        out = {"size": {w: num_a[w] / den_a for w in WINDOWS} if ok(den_a) else None,
               "other_group": {w: num_b[w] / den_b for w in WINDOWS} if ok(den_b) else None,
               "older_recall": {w: num_h[w] / den_h for w in WINDOWS} if ok(den_h) else None,
               "size_lag": {w: num_l[w] / den_a for w in WINDOWS} if ok(den_a) else None,
               "raw": {"size": (num_a, den_a), "other_group": (num_b, den_b), "older_recall": (num_h, den_h),
                       "size_lag": (num_l, den_a)},
               "peers": den_a}
        cache[key] = out
        return out

    lo_d = first_day + QUIET
    own = {}

    def own_rate(s, w):
        """Self-controlled rate: the site's own share of quiet days followed by a notice within w days."""
        if (s, w) in own:
            return own[(s, w)]
        ds = D.get(s, [])
        if not ds:
            own[(s, w)] = 0.0
            return 0.0
        hi_w = cutoff - w
        busy, last = 0, None
        for x in ds:
            a, b = x, x + QUIET
            if last and a <= last[1] + 1:
                last = (last[0], max(last[1], b))
            else:
                if last:
                    busy += max(0, min(last[1], hi_w) - max(last[0], lo_d) + 1)
                last = (a, b)
        busy += max(0, min(last[1], hi_w) - max(last[0], lo_d) + 1)
        quiet_days = (hi_w - lo_d + 1) - busy
        qual = sum(max(0, min(b, hi_w) - max(a, lo_d) + 1) for a, b in cb._qualifying(ds, w, 0, QUIET))
        own[(s, w)] = qual / quiet_days if quiet_days > 0 else None
        return own[(s, w)]

    def follow(s, d):
        ds = D.get(s, [])
        i = bisect.bisect_right(ds, d)
        return [(x, nid, how) for x in ds[i:bisect.bisect_right(ds, d + max(WINDOWS))] for nid, how in touch[s][x]]

    def outcomes(fu, e, ep):
        d, out = e["day"], {}
        for w in WINDOWS:
            if not e["complete"][w]:
                continue
            f = [x for x in fu if x[0] <= d + w]
            o = {"any": int(bool(f)), "lag": int(any(x[0] > d + LAG for x in f)),
                 "dedup": int(any(notices[x[1]]["title_key"] not in e["titles"] for x in f)),
                 "other_brand": int(any(notices[x[1]]["brands"] and e["brands"]
                                        and not cb.same_brand(notices[x[1]]["brands"], e["brands"]) for x in f))}
            for name, eps in ep.items():
                o[name] = int(any(x[1] not in eps for x in f))
            out[w] = o
        return out

    # ---- ring 1 units: the event's own plant
    r1 = []
    for e in events:
        fu = follow(e["site"], e["day"])
        ep = {nm: episode(notices, e["trigger"], {x[1] for x in fu}, gap, LINKS[k]) for nm, (gap, k) in EP_RULES.items()}
        e["ep_r1"] = ep
        r1.append({"e": e, "cluster": e["site"], "site": e["site"], "out": outcomes(fu, e, ep),
                   "base": base(e["site"], e["day"], None), "follow": fu})

    # ---- ring 3 units: (event, other site of the group)
    pairs, n_same_day, n_recent, n_no_peers = [], 0, 0, 0
    g_events = [e for e in events if e["group"] is not None]
    for e in g_events:
        U, d, g = e["site"], e["day"], e["group"]
        comp_u, town_u = G["companies"].get(U, set()), G["town"].get(U)
        cands = {nid for s in members[g] for x in D.get(s, []) if d <= x <= d + max(WINDOWS) for nid, _ in touch[s][x]}
        ep = {nm: episode(notices, e["trigger"], cands, gap, LINKS[k]) for nm, (gap, k) in EP_RULES.items()}
        e["group_quiet"], e["pairs"] = True, []
        for V in sorted(members[g] - {U}):
            ds = D.get(V, [])
            i = bisect.bisect_left(ds, d - QUIET)
            if i < len(ds) and ds[i] <= d:
                if ds[i] < d:
                    e["group_quiet"] = False
                if d in touch.get(V, {}):
                    n_same_day += 1
                else:
                    n_recent += 1
                continue
            b = base(V, d, g)
            n_no_peers += b["size"] is None
            fu = follow(V, d)
            p = {"e": e, "site": V, "group": g, "cluster": g,
                 "same_company": bool(comp_u & G["companies"].get(V, set())),
                 "same_town": town_u is not None and G["town"].get(V) == town_u,
                 "same_country": sites[V]["country"] == sites[U]["country"],
                 "hist": i > 0, "base": b, "out": outcomes(fu, e, ep), "follow": fu,
                 "own": {w: own_rate(V, w) for w in WINDOWS} if full else {}}
            pairs.append(p)
            e["pairs"].append(p)

    # ring 1 draws with cascade_backtest's own seed over the same plants (sorted): the raw interval is then exactly the
    # published one, and the episode variants use the same draws (paired)
    B1 = make_block(r1, boot, cb.SEED if seed == SEED else seed)
    B3 = make_block(pairs, boot, seed)
    allu = lambda u: True

    def ep_blocks(B, like_for_like=None):
        out = {}
        for nm in EP_RULES:
            out[EP_LABEL[nm]] = {"size_matched": B(outcome=nm), "older_recall": B(outcome=nm, base_key="older_recall")}
            if like_for_like:
                out[EP_LABEL[nm]]["older_recall_like_for_like"] = B(like_for_like, outcome=nm, base_key="older_recall")
        return out

    R1 = {"headline": dict(B1(), window_days=HW),
          "conservative_older_recall": B1(base_key="older_recall"),
          "episodes": ep_blocks(B1)}
    R3 = {"headline": dict(B3(), window_days=HW),
          "conservative_like_for_like": B3(lambda p: p["hist"], base_key="older_recall"),
          "episodes": ep_blocks(B3, like_for_like=lambda p: p["hist"])}
    if not full:
        return {"ring1": R1, "ring3": R3, "seconds": round(time.time() - t0, 1)}

    # ---- ring 1, more
    R1["later_notices_only"] = B1(outcome="lag", base_key="size_lag")
    R1["without_reissues"] = B1(outcome="dedup")
    R1["windows"] = [{"window_days": w, "size_matched": B1(w=w), "episodes_7_days": B1(w=w, outcome="ep7"),
                      "episodes_7_days_older_recall": B1(w=w, outcome="ep7", base_key="older_recall")} for w in WINDOWS]
    hu = [u for u in r1 if HW in u["out"] and u["base"]["size"] and u["out"][HW]["any"]]
    R1["cascades_split_by_episode"] = {
        "cascades": len(hu), "only_same_episode_7_days": sum(1 for u in hu if not u["out"][HW]["ep7"]),
        "with_another_episode_7_days": sum(u["out"][HW]["ep7"] for u in hu),
        "with_another_episode_30_days": sum(u["out"][HW]["ep30"] for u in hu)}
    R1["examples_episode"] = examples_r1(r1, notices)

    # ---- ring 3, more
    def group_level(w=HW, outcome="any"):
        L = len(B3.pos)
        k, b = [0.0] * L, [0.0] * L
        nev = 0
        for e in g_events:
            ps = [p for p in e["pairs"] if w in p["out"] and p["base"]["size"]]
            if not ps:
                continue
            nev += 1
            i = B3.pos[e["group"]]
            k[i] += max(p["out"][w][outcome] for p in ps)
            b[i] += 1 - math.prod(1 - p["base"]["size"][w] for p in ps)
        K, Bx = sum(k), sum(b)
        lifts = [sum(k[i] for i in dr) / sum(b[i] for i in dr) for dr in B3.draws if sum(b[i] for i in dr) > 0]
        return {"events": nev, "events_with_another_site_recalled": int(K), "expected": round(Bx, 2),
                "rate": r3(K / nev) if nev else None, "base": r3(Bx / nev) if nev else None, "lift": r2(K / Bx) if Bx else None,
                "lift_ci": [r2(pct(lifts, .025)), r2(pct(lifts, .975))] if len(lifts) > 20 else None}

    top = [g for g, _ in sorted(((g, len(members[g])) for g in multi), key=lambda x: -x[1])[:5]]
    R3["windows"] = [{"window_days": w, "size_matched": B3(w=w), "later_notices_only": B3(w=w, outcome="lag", base_key="size_lag"),
                      "episodes_7_days": B3(w=w, outcome="ep7")} for w in WINDOWS]
    R3["controls"] = {"size_matched_outside_group": R3["headline"],
                      "size_matched_in_another_group": B3(base_key="other_group"),
                      "size_matched_with_older_recall": B3(base_key="older_recall"),
                      "like_for_like_older_recall": R3["conservative_like_for_like"],
                      "own_rate_of_the_same_sites": B3(base_key="own")}
    R3["weighting"] = {"per_site_pair": R3["headline"], "each_event_weighs_one": B3(weight="event"),
                       "group_level_any_other_site": group_level(),
                       "group_level_any_other_site_other_episode_7_days": group_level(outcome="ep7")}
    R3["parts"] = {
        "same_operating_company": B3(lambda p: p["same_company"]),
        "same_operating_company_other_episode_7_days": B3(lambda p: p["same_company"], outcome="ep7"),
        "same_operating_company_like_for_like": B3(lambda p: p["same_company"] and p["hist"], base_key="older_recall"),
        "same_operating_company_older_recall_control": B3(lambda p: p["same_company"], base_key="older_recall"),
        "other_company_same_group": B3(lambda p: not p["same_company"]),
        "other_company_same_group_older_recall_control": B3(lambda p: not p["same_company"], base_key="older_recall")}
    R3["robustness"] = {
        "without_same_town_sites": B3(lambda p: not p["same_town"]),
        "same_country_as_first_plant": B3(lambda p: p["same_country"]),
        "later_notice_not_a_reissue": B3(outcome="dedup"),
        "later_notice_more_than_7_days_after": B3(outcome="lag", base_key="size_lag"),
        "group_quiet_180_days_before": B3(lambda p: p["e"]["group_quiet"]),
        "other_sites_without_older_recall": B3(lambda p: not p["hist"]),
        "without_the_largest_group": dict(B3(lambda p: p["group"] != top[0]), group=G["name"].get(top[0], top[0])) if top else None,
        "without_the_5_largest_groups": B3(lambda p: p["group"] not in top),
        "without_the_5_largest_groups_like_for_like": B3(lambda p: p["group"] not in top and p["hist"], base_key="older_recall"),
        "same_operating_company_without_same_town_sites": B3(lambda p: p["same_company"] and not p["same_town"])}
    R3["by_group_size"] = [dict(B3(lambda p, lo=lo, hi=hi: lo <= len(members[p["group"]]) <= hi), sites_in_group=bnd)
                           for bnd, lo, hi in GROUP_BANDS]
    R3["by_hazard_of_first_recall"] = [dict(B3(lambda p, h=h: p["e"]["hazard"] == h), hazard=h) for h in cb.HAZARD_KEYS]
    by_g = collections.defaultdict(lambda: [0, 0.0, 0, set()])
    for p in pairs:
        if HW in p["out"] and p["base"]["size"]:
            x = by_g[p["group"]]
            x[0] += p["out"][HW]["any"]
            x[1] += p["base"]["size"][HW]
            x[2] += 1
            x[3].add(id(p["e"]))
    R3["by_group_top"] = [{"group": G["name"].get(g, g), "sites_in_group": len(members[g]), "events": len(x[3]),
                           "pairs": x[2], "observed": x[0], "expected": round(x[1], 2), "lift": r2(x[0] / x[1]) if x[1] else None}
                          for g, x in sorted(by_g.items(), key=lambda kv: -kv[1][2])[:15]]
    ob = [p for p in pairs if HW in p["out"] and p["out"][HW]["any"] and p["base"]["size"]]
    R3["other_brand"] = {"pairs_with_a_notice": len(ob),
                         "later_notice_names_another_brand": sum(p["out"][HW]["other_brand"] for p in ob),
                         "later_notice_in_another_episode_7_days": sum(p["out"][HW]["ep7"] for p in ob),
                         "share_other_brand": r3(sum(p["out"][HW]["other_brand"] for p in ob) / len(ob)) if ob else None}
    ev_ok = [e for e in g_events if e["complete"][HW]]
    R3["counts"] = {
        "sites_with_operator": len(group_of) + G["ambiguous_sites"], "sites_left_out_two_groups": G["ambiguous_sites"],
        "groups_with_2_or_more_sites": len(multi), "sites_in_those_groups": len(in_multi),
        "events_at_a_group_site": len(g_events), "events_with_complete_90_day_window": len(ev_ok),
        "events_with_at_least_one_counted_site": sum(1 for e in ev_ok if any(HW in p["out"] for p in e["pairs"])),
        "groups_with_events": len({e["group"] for e in ev_ok}),
        "other_sites_skipped_touched_same_day": n_same_day, "other_sites_skipped_recent_notice": n_recent,
        "pairs_counted": len(pairs), "pairs_without_5_size_peers": n_no_peers,
        "distinct_other_sites_counted": len({p["site"] for p in pairs if HW in p["out"] and p["base"]["size"]}),
        "distinct_other_sites_with_a_notice": len({p["site"] for p in pairs if HW in p["out"] and p["base"]["size"]
                                                   and p["out"][HW]["any"]}),
        "pairs_same_company": sum(p["same_company"] for p in pairs),
        "pairs_other_company_same_group": sum(not p["same_company"] for p in pairs)}
    R3["examples"] = examples_r3(g_events, notices, G)
    if created:  # plant size used for matching is today's: how much of it was already in OFF on the event day
        tot = known = 0
        for u in r1:
            if HW in u["out"] and u["base"]["size"]:
                codes = data["site_products"].get(u["site"], ())
                tot += len(codes)
                known += sum(1 for c in codes if created.get(c, INF) < u["e"]["day"])
        R1["plant_products_already_in_off_on_event_day"] = {"products_today": tot, "already_in_off": known,
                                                            "share": r3(known / tot) if tot else None}
    return {"ring1": R1, "ring3": R3, "events_replicated": len(events), "seconds": round(time.time() - t0, 1)}


def note_of(notices, nid):
    n = notices[nid]
    return {"id": nid, "date": iso(n["day"]), "brand": n["brand"], "hazard": n["hazard"], "reason": n["reason"][:120],
            "lots": sorted(n["lots"])[:4], "url": n["url"]}


def examples_r1(r1, notices, n=6):
    """Cascades that the episode rule removes (same episode only) and keeps (another episode), three each."""
    out = {"removed_same_episode": [], "kept_other_episode": []}
    for u in sorted(r1, key=lambda u: -u["e"]["day"]):
        if HW not in u["out"] or not u["base"]["size"] or not u["out"][HW]["any"]:
            continue
        key = "kept_other_episode" if u["out"][HW]["ep7"] else "removed_same_episode"
        if len(out[key]) >= n // 2:
            continue
        e = u["e"]
        later = [x for x in u["follow"] if x[0] <= e["day"] + HW]
        out[key].append({"plant": e["site"], "first_date": iso(e["day"]), "first": [note_of(notices, i) for i in e["trigger"][:2]],
                         "later": [dict(note_of(notices, nid), days_after=x - e["day"], same_episode=nid in e["ep_r1"]["ep7"])
                                   for x, nid, _ in later[:4]]})
    return out


def examples_r3(events, notices, G, n=8):
    cand = []
    for e in events:
        hit = [p for p in e["pairs"] if HW in p["out"] and p["out"][HW]["any"]]
        if hit:
            cand.append((e, hit))
    cand.sort(key=lambda x: (-sum(p["out"][HW]["other_brand"] for p in x[1]), -len(x[1]), -x[0]["day"]))
    out, seen = [], set()
    for e, hit in cand:
        if e["group"] in seen:
            continue
        seen.add(e["group"])
        later = []
        for p in hit[:4]:
            x = [f for f in p["follow"] if f[0] <= e["day"] + HW][0]
            later.append(dict(note_of(notices, x[1]), plant=p["site"], days_after=x[0] - e["day"], link=x[2],
                              same_operating_company=p["same_company"], other_episode=bool(p["out"][HW]["ep7"])))
        out.append({"group": G["name"].get(e["group"], e["group"]), "first_plant": e["site"],
                    "first_date": iso(e["day"]), "hazard": e["hazard"], "first": [note_of(notices, i) for i in e["trigger"][:3]],
                    "other_sites_counted": sum(1 for p in e["pairs"] if HW in p["out"]),
                    "other_sites_with_a_notice_within_90_days": len(hit), "later": later})
        if len(out) >= n:
            break
    return out


# ====================================================================== ring 2 (independent recomputation)
# a lifted recall (store v11e) is no recall: neither a trigger nor an outcome
R2_QUERIES = {
    "notices": "MATCH (r:Recall) WHERE r.date IS NOT NULL AND r.date <> '' AND coalesce(r.status, '') <> 'lifted' "
               "RETURN r.id AS id, r.date AS date, r.lots AS lots, r.title AS title, r.reason AS reason, r.risk AS risk",
    "recalls": "MATCH (r:Recall)-[:RECALLS]->(p:Product) WHERE coalesce(r.status, '') <> 'lifted' "
               "RETURN r.id AS id, p.code AS code",
    "named": "MATCH (r:Recall)-[c:CONCERNS_INGREDIENT]->(i:Ingredient) WHERE c.confidence >= 0.6 "
             "AND coalesce(r.status, '') <> 'lifted' "
             "RETURN r.id AS id, i.id AS ing, c.agent AS agent, c.how AS how",
    "has": "MATCH (p:Product)-[:HAS_INGREDIENT]->(i:Ingredient) RETURN p.code AS code, i.id AS ing",
    "is_a": "MATCH (a:Ingredient)-[:IS_A]->(b:Ingredient) RETURN a.id AS a, b.id AS b",
    "cat": "MATCH (p:Product) WHERE p.category IS NOT NULL AND p.category <> '' RETURN p.code AS code, p.category AS cat",
}
R2_GENERIC = {"en:spice", "en:herb", "en:flour"}
R2_GUMS = ("en:e410", "en:e412")  # locust bean gum and guar gum, the two thickeners of the 2021 ethylene oxide wave


def ring2_load(db):
    q = runner(db)
    return {k: q(c) for k, c in R2_QUERIES.items()}


def ring2(rows, named_rows, lookback, boot, created=None, seed=SEED, window=90, quiet=90, min_controls=20, gap=7):
    """Written from the definitions only. Event: first naming of ingredient I (per family) after `quiet` days without
    one; the products listing I (or a narrower ingredient, through IS_A) that were never recalled on or before d are
    followed for `window` days; expected = their count times the recall rate of never-recalled products of the same
    OFF category that do not list I (categories with at least `min_controls` such products).
    Variants: 'all' (as published), 'episode_7_days' / 'episode_30_days' (recalls by a notice of the trigger's
    episode, chained over 7 or 30 days, do not count, on both sides; the episode is made of notices that concern I),
    'same_cause' (no later notice that concerns I with the trigger's hazard counts), 'wave_symmetric' (the 7-day
    episode, plus every notice with the trigger's hazard published inside the episode's span, do not count: the same
    outbreak is taken out of the controls too), 'other_hazard_only' (only recalls for another hazard than the
    trigger's count, on both sides), 'as_of_off' (only products already in OFF on day d)."""
    od = lambda s: datetime.date.fromisoformat(str(s)[:10]).toordinal()
    day = {r["id"]: od(r["date"]) for r in rows["notices"]}
    meta = {r["id"]: {"day": day[r["id"]], "lots": lot_tokens(r["lots"]), "title_key": cb.slug(r["title"] or ""),
                      "hazard": cb.hazard_of(r["reason"], r["risk"])} for r in rows["notices"]}
    first, rec, ncodes = {}, collections.defaultdict(list), collections.defaultdict(set)
    per_month = collections.Counter()
    for r in rows["recalls"]:
        if r["id"] in day:
            first[r["code"]] = min(first.get(r["code"], INF), day[r["id"]])
            rec[r["code"]].append((day[r["id"]], r["id"]))
            ncodes[r["id"]].add(r["code"])
            per_month[iso(day[r["id"]])[:7]] += 1
    busy_months = [m for m, c in per_month.items() if c >= 10]  # data start: first month with 10 recalled products
    start = od(min(busy_months) + "-01") if busy_months else None
    last = max(day.values()) if day else None
    rnotes = sorted((day[n], n) for n in ncodes)
    rdays = [x for x, _ in rnotes]
    parents = collections.defaultdict(set)
    for r in rows["is_a"]:
        parents[r["a"]].add(r["b"])
    memo = {}

    def ancestors(i):
        if i not in memo:
            seen, stack = {i}, [i]
            while stack:
                for p in parents.get(stack.pop(), ()):
                    if p not in seen:
                        seen.add(p)
                        stack.append(p)
            memo[i] = seen
        return memo[i]
    holders = collections.defaultdict(set)
    for r in rows["has"]:
        for a in ancestors(r["ing"]):
            holders[a].add(r["code"])
    cat = {r["code"]: r["cat"].strip() for r in rows["cat"] if r["cat"] and r["cat"].strip()}
    cat_days = collections.defaultdict(list)
    for c, k in cat.items():
        cat_days[k].append(first.get(c, INF))
    for k in cat_days:
        cat_days[k].sort()
    naming = collections.defaultdict(lambda: collections.defaultdict(set))  # (family, ing) -> day -> notices
    naming_any = collections.defaultdict(list)                               # ing -> [(day, notice)] any family
    how_of = collections.defaultdict(set)
    for r in named_rows:
        if r["id"] not in day:
            continue
        fam = "allergen" if r["agent"] == "undeclared_allergen" else "contaminant"
        naming[(fam, r["ing"])][day[r["id"]]].add(r["id"])
        naming_any[r["ing"]].append((day[r["id"]], r["id"]))
        how_of[(fam, r["ing"], day[r["id"]])].add(r.get("how") or "?")

    naming_ids = collections.defaultdict(set)
    for ing, lst in naming_any.items():
        naming_ids[ing] = {n for _, n in lst}

    def concerns(n, ing):  # the notice names the ingredient, or recalls a product that lists it
        return n in naming_ids[ing] or any(c in holders[ing] for c in ncodes.get(n, ()))

    def counts(sorted_days, d):
        a = bisect.bisect_right(sorted_days, d)
        return len(sorted_days) - a, bisect.bisect_right(sorted_days, d + window) - a

    evs = []
    for (fam, ing), byday in (naming.items() if start is not None else ()):
        if ing in R2_GENERIC or ing not in holders:
            continue
        ds = sorted(byday)
        for j, d in enumerate(ds):
            if (j > 0 and d - ds[j - 1] <= quiet) or d < start + lookback or d + window > last:
                continue
            evs.append((d, fam, ing))
    evs.sort()
    variants = (["all", "episode_7_days", "episode_30_days", "same_cause", "wave_symmetric", "other_hazard_only"]
                + (["as_of_off"] if created else []))
    # as of sweep: per category, sorted first-recall days of the products already in OFF on day d
    by_created = sorted((created.get(c, INF), c) for c in cat) if created else []
    asof_cat, ptr = collections.defaultdict(list), 0
    res_events = {v: [] for v in variants}
    observed_notices, obs_created = set(), [0, 0]
    followed_created = [0, 0]
    for d, fam, ing in evs:
        if created:
            while ptr < len(by_created) and by_created[ptr][0] < d:
                c = by_created[ptr][1]
                bisect.insort(asof_cat[cat[c]], first.get(c, INF))
                ptr += 1
        exp_cat = collections.defaultdict(list)
        for c in holders[ing]:
            k = cat.get(c)
            if k and first.get(c, INF) > d:
                exp_cat[k].append(c)
        seed_ids = naming[(fam, ing)][d]
        lo_i, hi_i = bisect.bisect_right(rdays, d), bisect.bisect_right(rdays, d + window)
        pool = {n for _, n in rnotes[bisect.bisect_left(rdays, d):hi_i]} | {n for x, n in naming_any[ing] if d <= x <= d + window}
        cands = {n for n in pool if concerns(n, ing)}
        # same episode: same hazard within 7 days (chained), same lot or same product title, among notices that
        # concern the ingredient; "same cause": any later notice of the trigger's hazard that concerns the ingredient
        ep = episode(meta, seed_ids, cands, gap)
        ep30 = episode(meta, seed_ids, cands, 30)
        trig_hz = {meta[n]["hazard"] for n in seed_ids}
        cause = {n for n in cands if meta[n]["hazard"] in trig_hz}
        # the same outbreak seen by every product: notices recalling products in (d, d + window] with the trigger's
        # hazard, inside the 7-day episode's span (wave_symmetric) or anywhere in the window (other_hazard_only)
        later = [n for _, n in rnotes[lo_i:hi_i]]
        span = (min(meta[n]["day"] for n in ep), max(meta[n]["day"] for n in ep))
        wave = ep | {n for n in later if meta[n]["hazard"] in trig_hz and span[0] <= meta[n]["day"] <= span[1]}
        other = {n for n in later if meta[n]["hazard"] in trig_hz}
        hits = {}
        for name, excl in (("episode_7_days", ep), ("episode_30_days", ep30), ("same_cause", cause),
                           ("wave_symmetric", wave), ("other_hazard_only", other)):
            h = set()
            for _, n in rnotes[lo_i:hi_i]:
                if n not in excl:
                    h.update(c for c in ncodes[n] if first.get(c, INF) > d)
            hits[name] = (h, collections.Counter(cat[c] for c in h if c in cat))
        for v in variants:
            O = E = N = CE = CH = 0.0
            for k, codes in exp_cat.items():
                if v == "as_of_off":
                    codes = [c for c in codes if created.get(c, INF) < d]
                    el_all, hit_all = counts(asof_cat[k], d)
                else:
                    el_all, hit_all = counts(cat_days[k], d)
                e_el = len(codes)
                if v in ("all", "as_of_off"):
                    e_hit = sum(1 for c in codes if first.get(c, INF) <= d + window)
                    c_hit = hit_all - e_hit
                else:
                    h, hc = hits[v]
                    e_hit = sum(1 for c in codes if c in h)
                    c_hit = hc.get(k, 0) - e_hit
                c_el = el_all - e_el
                if not e_el or c_el < min_controls:
                    continue
                N += e_el
                O += e_hit
                E += e_el * c_hit / c_el
                CE += c_el
                CH += c_hit
                if v == "all":
                    for c in codes:
                        followed_created[0] += 1
                        followed_created[1] += bool(created and created.get(c, INF) < d)
                        if first.get(c, INF) <= d + window:
                            obs_created[0] += 1
                            obs_created[1] += bool(created and created.get(c, INF) < d)
                            observed_notices.update(n for x, n in rec[c] if d < x <= d + window)
            if N:
                res_events[v].append({"family": fam, "ingredient": ing, "day": iso(d), "followed": int(N), "observed": int(O),
                                      "expected": round(E, 3), "controls": int(CE), "controls_recalled": int(CH),
                                      "trigger_link": sorted(how_of[(fam, ing, d)]), "episode_notices": len(ep),
                                      "episode_span_days": span[1] - span[0], "wave_notices": len(wave)})
    out = {"data_start": iso(start) if start else None, "data_last": iso(last) if last else None, "lookback_days": lookback,
           "namings_used": sum(len(ms) for bd in naming.values() for ms in bd.values())}
    for fam in ("contaminant", "allergen"):
        out[fam] = {}
        for v in variants:
            evv = [e for e in res_events[v] if e["family"] == fam]
            out[fam][v] = summarize_r2(evv, boot, seed)
        a = [e for e in res_events["all"] if e["family"] == fam]
        out[fam]["all"]["e410_events"] = [e for e in a if e["ingredient"] == "en:e410"]
        out[fam]["all"]["top_events"] = sorted(a, key=lambda e: -e["observed"])[:8]
        out[fam]["all"]["without_e410"] = summarize_r2([e for e in a if e["ingredient"] != "en:e410"], 0, seed)
        out[fam]["all"]["without_e410_and_e412"] = summarize_r2([e for e in a if e["ingredient"] not in R2_GUMS], 0, seed)
        out[fam]["episode_7_days"]["without_e410_and_e412"] = summarize_r2(
            [e for e in res_events["episode_7_days"] if e["family"] == fam and e["ingredient"] not in R2_GUMS], 0, seed)
        out[fam]["episode_7_days"]["e410_events"] = [e for e in res_events["episode_7_days"] if e["family"] == fam and e["ingredient"] == "en:e410"]
    out["observed_products_all_families"] = {
        "followed_product_events": followed_created[0], "followed_already_in_off_on_day_d": followed_created[1],
        "observed": obs_created[0], "observed_already_in_off_on_day_d": obs_created[1],
        "distinct_notices_behind_observed": len(observed_notices)} if created else None
    return out


def summarize_r2(evs, boot, seed):
    by_ing = collections.defaultdict(lambda: [0.0, 0.0])
    for e in evs:
        by_ing[e["ingredient"]][0] += e["observed"]
        by_ing[e["ingredient"]][1] += e["expected"]
    keys = sorted(by_ing)
    rng = random.Random(seed)
    lifts = []
    for _ in range(boot):
        o = x = 0.0
        for kk in rng.choices(keys, k=len(keys)):
            o += by_ing[kk][0]
            x += by_ing[kk][1]
        if x > 0:
            lifts.append(o / x)
    O, E = sum(e["observed"] for e in evs), sum(e["expected"] for e in evs)
    N, CE, CH = sum(e["followed"] for e in evs), sum(e["controls"] for e in evs), sum(e["controls_recalled"] for e in evs)
    return {"events": len(evs), "ingredients": len(keys), "followed": N, "observed": int(O),
            "followed_rate": r3(O / N) if N else None, "controls": CE, "controls_recalled": CH,
            "controls_rate": r3(CH / CE) if CE else None, "expected": round(E, 2), "lift": r2(O / E) if E else None,
            "lift_ci": [r2(pct(lifts, .025)), r2(pct(lifts, .975))] if len(lifts) > 20 else None,
            "top_ingredients": sorted(({"ingredient": k, "observed": int(v[0]), "expected": round(v[1], 2),
                                        "lift": r2(v[0] / v[1]) if v[1] else None} for k, v in by_ing.items()),
                                      key=lambda x: -x["observed"])[:6]}


def edges_from_file(path, recall_ids):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if (r.get("confidence") or 0) >= 0.6 and r["recall"] in recall_ids:
                rows.append({"id": r["recall"], "ing": r["ingredient"], "agent": r["agent"], "how": r["how"]})
    return rows


# ====================================================================== summary and table
def summary(res):
    """One line per ring and variant, 90-day window: raw, episode-deduplicated (7 and 30 days), and the conservative
    control. Ring 1 and 3 units: events (ring 1) or (event, other site) pairs (ring 3); ring 2: product-events."""
    k13 = ("units", "events", "clusters", "observed", "rate", "expected", "base", "lift", "lift_ci", "controls",
           "controls_with_a_notice")
    pick = lambda b, ks=k13: {k: b.get(k) for k in ks if k in b}
    r1, r3 = res["ring1"], res["ring3"]
    e1, e3 = r1["episodes"], r3["episodes"]
    out = {"ring1_same_plant": {
        "raw": pick(r1["headline"]), "episodes_7_days": pick(e1["chained_7_days"]["size_matched"]),
        "episodes_30_days": pick(e1["chained_30_days"]["size_matched"]),
        "conservative_raw": pick(r1["conservative_older_recall"]),
        "conservative_episodes_7_days": pick(e1["chained_7_days"]["older_recall"]),
        "conservative_episodes_30_days": pick(e1["chained_30_days"]["older_recall"])},
        "ring3_same_group": {
        "raw": pick(r3["headline"]), "episodes_7_days": pick(e3["chained_7_days"]["size_matched"]),
        "episodes_30_days": pick(e3["chained_30_days"]["size_matched"]),
        "conservative_raw": pick(r3["conservative_like_for_like"]),
        "conservative_episodes_7_days": pick(e3["chained_7_days"]["older_recall_like_for_like"]),
        "conservative_episodes_30_days": pick(e3["chained_30_days"]["older_recall_like_for_like"])}}
    if "weighting" in r3:
        out["ring3_same_group"]["group_level_raw"] = r3["weighting"]["group_level_any_other_site"]
        out["ring3_same_group"]["group_level_episodes_7_days"] = r3["weighting"]["group_level_any_other_site_other_episode_7_days"]
    k2 = ("events", "ingredients", "followed", "observed", "followed_rate", "expected", "lift", "lift_ci", "controls",
          "controls_recalled", "controls_rate")
    for g in ("strict_graph", "original_edges"):
        if not res["ring2"].get(g):
            continue
        for fam in ("contaminant", "allergen"):
            a60, a90 = res["ring2"][g]["lookback_60"][fam], res["ring2"][g]["lookback_90"][fam]
            out[f"ring2_{fam}_{g}"] = {
                "raw": pick(a60["all"], k2), "episodes_7_days": pick(a60["episode_7_days"], k2),
                "episodes_30_days": pick(a60["episode_30_days"], k2), "same_cause": pick(a60["same_cause"], k2),
                "episodes_7_days_wave_symmetric": pick(a60["wave_symmetric"], k2),
                "other_hazard_only": pick(a60["other_hazard_only"], k2),
                "conservative_raw": pick(a90["all"], k2), "conservative_episodes_7_days": pick(a90["episode_7_days"], k2),
                "conservative_episodes_30_days": pick(a90["episode_30_days"], k2),
                "conservative_episodes_7_days_wave_symmetric": pick(a90["wave_symmetric"], k2),
                "conservative_other_hazard_only": pick(a90["other_hazard_only"], k2)}
    if res.get("as_of_off"):
        out["as_of_off_links"] = res["as_of_off"]["links"]
    return out


# the table of docs/BACKTESTS.md: row -> (label, what one unit is, summary block, keys of its three cells)
TABLE_ROWS = {
    "ring1_same_plant": ("1. Same plant", "first recalls at a plant (events)", "ring1_same_plant",
                         ("raw", "episodes_7_days", "conservative_episodes_7_days")),
    "ring2_contaminant": ("2. Same ingredient, contaminants", "product follow-ups (a product counts in each event)",
                          "ring2_contaminant_strict_graph",
                          ("raw", "episodes_7_days_wave_symmetric", "conservative_episodes_7_days_wave_symmetric")),
    "ring2_allergen": ("2. Same ingredient, undeclared allergens", "product follow-ups (a product counts in each event)",
                       "ring2_allergen_strict_graph", ("raw", "episodes_7_days", "conservative_episodes_7_days")),
    "ring3_same_group": ("3. Same group", "(first recall, other plant of the group) pairs", "ring3_same_group",
                         ("raw", "episodes_7_days", "conservative_episodes_7_days")),
}
TABLE_COLUMNS = ("every_notice", "one_per_episode", "conservative_per_episode")
TABLE_NOTE = ("90-day window, 95% bootstrap intervals. Conservative: rings 1 and 3 against similar plants that also had "
              "recalls before (ring 3 like for like); ring 2 with a 90-day lookback, which leaves the 2021 wave out. "
              "Ring 2 contaminants per episode: the episode and the notices of the trigger's hazard inside its span "
              "are taken out for every product, on both sides (wave_symmetric).")


def table(summ):
    """The four rows of the table, each cell with its lift, interval and denominators (same shape in verify_rings)."""
    rows = {}
    for key, (label, unit, block, cells) in TABLE_ROWS.items():
        row = {"label": label, "unit": unit}
        for col, ck in zip(TABLE_COLUMNS, cells):
            b = summ.get(block, {}).get(ck) or {}
            ring2 = key.startswith("ring2")
            row[col] = {"lift": b.get("lift"), "lift_ci": b.get("lift_ci"), "observed": b.get("observed"),
                        "expected": b.get("expected"), "units": b.get("followed" if ring2 else "units"),
                        "events": b.get("events"),
                        "controls": b.get("controls"),
                        "controls_with_a_notice": b.get("controls_recalled" if ring2 else "controls_with_a_notice"),
                        "source": f"summary.{block}.{ck}"}
        rows[key] = row
    return {"window_days": HW, "columns": list(TABLE_COLUMNS), "note": TABLE_NOTE, "rows": rows}


def fmt_cell(c):
    if not c or c.get("lift") is None:
        return "n/a"
    ci = " ; ".join("?" if x is None else f"{x:.2f}" for x in (c.get("lift_ci") or [None, None]))
    obs = c["observed"]
    obs = int(obs) if obs is not None and float(obs).is_integer() else obs
    return f"x{c['lift']:.2f} [{ci}] ({obs} vs {c['expected']} expected, {c['units']} units)"


def print_table(tab):
    for key, row in tab["rows"].items():
        print(f"{row['label']}")
        for col in tab["columns"]:
            print(f"   {col:26s} {fmt_cell(row[col])}")


DASHES = {0x2014: "-", 0x2013: "-"}  # house rule: no em or en dash, even in text copied from the data


def clean(o):
    if isinstance(o, str):
        return o.translate(DASHES)
    if isinstance(o, dict):
        return {clean(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set, frozenset)):
        return [clean(v) for v in o]
    return o


def shown_command(script, a, extra):
    """The command as run, file paths reduced to their names (the store is identified by its sha256)."""
    parts = ["RELATE_TELEMETRY=0", "python", f"scripts/{script}", os.path.basename(a.store)]
    for flag, val in extra:
        if val is None:
            continue
        parts += [flag, os.path.basename(str(val)) if flag != "--boot" else str(val)]
    return " ".join(parts)


# ====================================================================== main
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("store", help="a Whopakit store (opened read only); the full table needs the group and ingredient layers")
    ap.add_argument("-o", "--out", default="rings.json")
    ap.add_argument("--edges", default=None,
                    help="original recall -> ingredient edge file (JSON lines, with inferred edges), for ring 2 as first published")
    ap.add_argument("--off-created", default=None,
                    help="Open Food Facts code, created_t, last_modified_t (gzip TSV) for the 'as of' checks")
    ap.add_argument("--boot", type=int, default=BOOT)
    a = ap.parse_args(argv)
    os.environ.setdefault("RELATE_TELEMETRY", "0")
    import relate
    t = time.time()
    store_sha = sha(a.store)  # before opening; read_only=True leaves the file byte for byte unchanged
    db = relate.connect(a.store, read_only=True)
    created = load_created(a.off_created)
    res = {"generated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "store": {"file": os.path.basename(a.store), "bytes": os.path.getsize(a.store), "sha256": store_sha,
                     "opened": "read_only=True"},
           "off_created": {"file": os.path.basename(a.off_created), "sha256": sha(a.off_created),
                           "products": len(created)} if created else None,
           "command": shown_command("rings_backtest.py", a, [("-o", a.out), ("--off-created", a.off_created),
                                                             ("--edges", a.edges),
                                                             ("--boot", a.boot if a.boot != BOOT else None)]),
           "params": {"windows": list(WINDOWS), "headline_window": HW, "quiet_days": QUIET, "lag_days": LAG,
                      "size_tol": SIZE_TOL, "min_peers": MIN_PEERS, "bootstrap": a.boot, "seed": SEED, "seed_ring1": cb.SEED,
                      "episode_rules": {EP_LABEL[k]: v for k, v in EP_RULES.items()}}}
    print("ring 1, reference module ...", flush=True)
    try:
        ref = ring1_reference(db, a.boot)
    except (ZeroDivisionError, ValueError) as e:  # a store too small for it (the 0.5 MB example has one plant)
        ref = {"skipped": f"cascade_backtest.compute does not run on this store ({type(e).__name__}: {e})"}
    print("  ", ref.get("headline") or ref["skipped"], flush=True)
    print("rings 1 and 3 ...", flush=True)
    data, G = load_all(db)
    cas = cascades(data, G, a.boot, created=created)
    h1 = cas["ring1"]["headline"]
    same = ((h1["events"], int(h1["observed"]), h1["lift"]) == (ref["headline"]["events"], ref["headline"]["cascades"],
                                                               ref["headline"]["lift"]) if "headline" in ref else None)
    res["ring1"] = {"reference_module": ref, **cas["ring1"],
                    "check": {"events_replicated": cas["events_replicated"], "reference_events_total": ref.get("events_total"),
                              "headline_identical_to_reference": same}}
    res["ring3"] = cas["ring3"]
    res["ring3"]["queries"] = {"groups": GROUP_QUERY.strip(), "ring3_path_for_one_recall": RING3_PATH.strip(),
                               "ring1_queries": {k: v.strip() for k, v in cb.QUERIES.items()},
                               "lots": LOTS_QUERY, "barcode_products": BARCODE_PRODUCTS_QUERY.strip()}
    print("   ring 1", h1, "\n   ring 1 episodes 7d", cas["ring1"]["episodes"]["chained_7_days"]["size_matched"],
          "\n   ring 3", cas["ring3"]["headline"], flush=True)
    if created:
        print("as of OFF ...", flush=True)
        data2, st = as_of_off(data, created)
        r = cb.analyse(data2, boot=min(a.boot, 500), details=False)
        w = {x["window_days"]: x for x in r["windows"]}[HW]
        keep = ("events", "cascades", "rate", "base", "lift", "lift_ci", "plants")
        c2 = cascades(data2, G, min(a.boot, 500), full=False)
        res["as_of_off"] = {"links": st,
                            "ring1_reference_module": {"headline": {k: r["headline"][k] for k in keep},
                                                       "conservative_older_recall": {k: w["size_matched_with_older_recall"][k] for k in keep}},
                            "ring1": c2["ring1"], "ring3": c2["ring3"]}
    print("ring 2 ...", flush=True)
    rows = ring2_load(db)
    ids = {r["id"] for r in rows["notices"]}
    res["ring2"] = {"queries": R2_QUERIES, "strict_graph": {}, "original_edges": {}}
    for lb in (60, 90):
        res["ring2"]["strict_graph"][f"lookback_{lb}"] = ring2(rows, rows["named"], lb, a.boot, created)
    if a.edges:
        er = edges_from_file(a.edges, ids)
        res["ring2"]["original_edges_file"] = {"file": os.path.basename(a.edges), "sha256": sha(a.edges),
                                               "edges_conf_0_6_in_graph": len(er)}
        for lb in (60, 90):
            res["ring2"]["original_edges"][f"lookback_{lb}"] = ring2(rows, er, lb, a.boot, created)
    for k in ("strict_graph", "original_edges"):
        for lb, v in res["ring2"][k].items():
            print("  ", k, lb, {f: {x: v[f][x]["lift"] for x in v[f]} for f in ("contaminant", "allergen")}, flush=True)
    db.close()
    summ = summary(res)
    head = list(res.items())
    res = dict(head[:5] + [("table", table(summ)), ("summary", summ)] + head[5:])
    res["runtime_s"] = round(time.time() - t, 1)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(clean(res), f, ensure_ascii=False, indent=1)
    print(f"\nThe three rings ({res['store']['file']}, sha256 {store_sha[:8]}...{store_sha[-8:]}):")
    print_table(res["table"])
    print(f"done in {res['runtime_s']}s -> {a.out}")


if __name__ == "__main__":
    main()
