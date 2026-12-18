#!/usr/bin/env python3
"""Whopakit: aggregates of the Products page (#/products), precomputed into static/data/products-overview.json.

Reads a COPY of the Relate store, opened read_only=True (the API and its store are never touched).
Every number in the JSON is computed here, from the graph: Open Food Facts (ODbL) products, scores, ingredients,
additives and allergens; the official plant lists for the towns of the example plants; the additive risk levels of
data/additives_risk.json (our own sourced rating, the one the product pages already show).

Own label vs brand: the same reference tables the site already uses (the supermarket own-label list of sp.js famType,
the retailer and group tables of scripts/galaxy/export_galaxy.py). A family in neither list counts as a brand.

Usage: python products_overview.py <store copy .rl> <worktree root> <out json>
"""
import collections, datetime, itertools, json, math, os, re, sys, time, unicodedata

import relate

STORE, ROOT, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
t0 = time.time()
db = relate.connect(STORE, read_only=True)


def q(cypher, params=None):
    t = time.time()
    rows = [{k: r[k] for k in r.keys()} for r in db.execute(cypher, params or {})]
    print(f"  {time.time() - t:5.1f}s {len(rows):7d} rows  {cypher.strip().splitlines()[0][:80]}", flush=True)
    return rows


# ------------------------------------------------------------------ text hygiene (same rules as app.py _clean)
TEST_SCAN = re.compile(r"(?i)\b(?:test[\s_-]*yuka|yuka[\s_-]*tes?t?|yuka)\b[\s_:-]*")


SYMBOLS = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]")
DASHES = re.compile("[\u2013\u2014]")


def clean(s):
    s = DASHES.sub("-", str(s or "")).strip()
    if "yuka" in s.lower():
        s = TEST_SCAN.sub(" ", s).strip(" -:_")
    s = SYMBOLS.sub("", s)                      # emoji in a few product names
    return re.sub(r"\s+", " ", s).strip(" ,;.-")


# ------------------------------------------------------------------ own label / big brand reference lists
def norm(s):  # sp.js norm()
    s = unicodedata.normalize("NFD", str(s or ""))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9+]+", " ", s).strip()


spjs = open(os.path.join(ROOT, "static", "sp.js"), encoding="utf-8").read()
RETAIL_JS = set(json.loads("[" + re.search(r"const RETAIL = \[(.*?)\];", spjs).group(1).replace("'", '"') + "]"))
BIG_JS = set(json.loads("[" + re.search(r"const BIG = \[(.*?)\];", spjs).group(1).replace("'", '"') + "]"))


def fam_type_js(name):  # sp.js famType()
    n = norm(name)
    if not n:
        return "other"
    if n in RETAIL_JS:
        return "retail"
    if n in BIG_JS:
        return "big"
    parts = n.split(" ")
    first2, first = " ".join(parts[:2]), parts[0]
    if first2 in RETAIL_JS or (len(first) > 2 and first in RETAIL_JS):
        return "retail"
    if first2 in BIG_JS or (len(first) > 2 and first in BIG_JS):
        return "big"
    return "other"


sys.path.insert(0, os.path.join(ROOT, "scripts", "galaxy"))
import export_galaxy as G  # noqa: E402  (tables only, main() is not run)

NOT_A_BRAND = {"sans-marque", "marque-distributeur", "neutre", "divers", "na", "non", "aucune", "autre", "generique",
               "generic", "no-brand", "unbranded", "sin-marca", "ohne-marke", "senza-marchio", "x", "none"} | G.IGNORE


def fam_kind(key, name):
    """'own' (supermarket own label), 'big' (brand of a large food group), 'brand' (any other brand), None (no brand)."""
    if not key or key in NOT_A_BRAND:
        return None
    gk = G.family_of(key)
    if G.FTYPE.get(gk) == "retailer" or fam_type_js(name) == "retail":
        return "own"
    if G.FTYPE.get(gk) == "manufacturer" or fam_type_js(name) == "big":
        return "big"
    return "brand"


# ------------------------------------------------------------------ food families (keywords on the OFF category)
FAMILIES = [
    ("meals", r"\bmeals?\b|\bplats?\b|pizza|lasagn|pasta|p[âa]tes\b|tortell|ravioli|gnocchi|sandwich|quiche|\btarts?\b|"
              r"salad|salade|\bsoups?\b|soupe|paella|couscous|hachis|cottage pie|sauerkraut|choucroute|cassoulet|burger|"
              r"\bwraps?\b|croque|panini|risotto|noodle|sushi|tabbouleh|taboul|tagliatell|sp[aä]etzle|gratin"),
    ("cheese", r"chees|fromage(?!s?[- ]blanc)|mozzarell|comt[ée]|emment|gouda|\bbries?\b|camembert|parmigian|parmesan|grana|"
               r"ricotta|burrata|\bfeta\b|roquefort|gorgonzola|mascarpone|reblochon|morbier|scamorza|stracchino|cheddar|"
               r"\bedam\b|maasdam|raclette|tomme|cancoillotte|munster|beaufort|cantal|halloumi|provolone|pecorino|"
               r"taleggio|manchego|saint[- ]nectaire|abondance|ossau|mimolette|chaource|coulommiers|epoisses|vacherin"),
    ("yogurt", r"yog|skyr|kefir|quark|fromages?[- ]blancs?|faisselle|petits?[- ]suisses?|dessert|(?<!black )pudding|"
               r"specialites laitieres|lait[s]?[- ]ferment|fermented milk|buttermilk|ice[- ]cream|sorbet|\bglaces?\b|"
               r"tiramisu|mousse au chocolat|flan|cr[eè]me[s]?[- ]br[uû]l|panna cotta|rice pudding|riz au lait"),
    ("fish", r"fish|poisson|salmon|saumon|tuna|\bthons?\b|sardin|mackerel|maquereau|trout|truite|herring|hareng|\bcods?\b|"
             r"cabillaud|\bhake\b|merlu|shrimp|crevette|prawn|seafood|surimi|\bcrabs?\b|mussel|moules?\b|oyster|hu[iî]tre|"
             r"scallop|saint[- ]jacques|anchov|anchois|tarama|caviar|\broes?\b|squid|calamar|fruits de mer|crustac|mollus|"
             r"\beels?\b|anguille|pollock|colin|haddock|eglefin|dorade|sea bream|octopus|poulpe|"
             r"preparations-made-from-fish"),
    ("other", r"chocolat|biscuit|cookie|cand(y|ies)|juice|\bjus\b|\bjams?\b|confiture|crisps|\bchips\b|cereal|bread|\bpains?\b|"
              r"\bcakes?\b|pastr|viennoiser|brioche|sauce|condiment|beverage|\bsodas?\b|\bwaters?\b|\bwines?\b|\bbeers?\b|"
              r"\boils?\b|hummus|plant-based|vegan|spread|honey|\bmiel\b|groceries|snack|crackers?|blinis"),
    ("milk", r"\bmilks?\b|\blaits?\b|butter|beurre|cream|cr[eè]me|\bghee\b"),
    ("deli", r"\bhams?\b|jambon|sausage|saucisse|saucisson|salami|chorizo|p[âa]t[ée]s?\b|terrine|rillette|bacon|lardon|"
             r"mortadell|bresaola|coppa|pancetta|merguez|chipolata|andouill|black pudding|boudin|knack|frankfurter|"
             r"prepared meats|meat products|cured|foie|foies|charcut|prosciutto|speck|jam[oó]n|rosette|cervelas|"
             r"strasbourg|breast slices|cooked .*slices|cold cuts|confit|galantine|mousses-de-foies|grattons|"
             r"italian meat products|smoked meat|pastrami|kebab"),
    ("eggs", r"\beggs?\b|\b[oœ]ufs?\b|oeufs"),
    ("meat", r"chicken|poulet|turkey|dinde|\bducks?\b|canard|\bbeef\b|b[oœ]euf|\bpork\b|\bporc\b|\bveal\b|\bveau\b|lamb|"
             r"agneau|rabbit|lapin|steak|\bmeats?\b|viande|poultry|volaille|ground|hach[ée]|roast|r[ôo]ti|cutlet|escalope|"
             r"thigh|drumstick|breast|aiguillettes|nugget|\bwings?\b|guinea fowl|pintade|quail|caille|goose|\boie\b|"
             r"magret|filet mignon|\bribs?\b|travers|osso|minced|patties|patty|tournedos|entrec[oô]te|game|gibier|venison"),
]
FAMILY_RX = [(k, re.compile(rx, re.I)) for k, rx in FAMILIES]


def food_family(cat):
    c = str(cat or "").replace("en:", " ").replace("fr:", " ").replace("-", " ")
    if not c.strip():
        return None
    for k, rx in FAMILY_RX:
        if rx.search(c):
            return k
    return "other"


# ------------------------------------------------------------------ read the graph
print("reading the store copy", STORE)
prods = {r["code"]: r for r in q("""
MATCH (p:Product)
RETURN p.code AS code, p.name AS name, p.image AS image, p.category AS category, p.nutriscore AS ns, p.nova AS nova,
       p.greenscore AS gs, p.additive_risk_max AS risk_max, p.has_ingredients AS has_ing,
       p.has_allergen_info AS has_alg, p.allergens AS allergens, p.traces AS traces""")}
made = collections.defaultdict(set)      # product -> plants
plant_info = {}
for r in q("""
MATCH (p:Product)-[:MADE_AT]->(pl:Plant)
RETURN p.code AS p, pl.code AS pl, pl.kind AS kind, pl.country AS country"""):
    made[r["p"]].add(r["pl"])
    plant_info[r["pl"]] = {"kind": r["kind"], "country": r["country"]}
fams = collections.defaultdict(dict)    # product -> {family key: name}
for r in q("""
MATCH (p:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
RETURN p.code AS p, f.key AS k, f.name AS n"""):
    fams[r["p"]][r["k"]] = r["n"]
sold_fr = {r["p"] for r in q("MATCH (p:Product)-[:SOLD_IN]->(:Country {code: 'FR'}) RETURN p.code AS p")}
contains = collections.defaultdict(set)  # additive -> products
for r in q("MATCH (p:Product)-[:CONTAINS]->(a:Additive) RETURN p.code AS p, a.code AS a"):
    contains[r["a"]].add(r["p"])
adds = {r["code"]: r for r in q("""
MATCH (a:Additive)
RETURN a.code AS code, a.name AS name, a.name_fr AS name_fr, a.name_de AS name_de, a.name_es AS name_es,
       a.name_it AS name_it, a.name_nl AS name_nl, a.name_pl AS name_pl, a.name_pt AS name_pt, a.risk AS risk,
       a.classes AS classes""")}

N = len(prods)
NS, NOVA, GS = list("abcde"), [1, 2, 3, 4], ["a+", "a", "b", "c", "d", "e", "f"]


def dist(values, keys):
    c = collections.Counter(values)
    known = sum(c[k] for k in keys)
    return {"known": known, "unknown": len(values) - known, "counts": {str(k): c[k] for k in keys}}


ns_d = dist([p["ns"] for p in prods.values()], NS)
nova_d = dist([p["nova"] for p in prods.values()], NOVA)
gs_d = dist([p["gs"] for p in prods.values()], GS)


def share(a, b):
    return round(a / b, 4) if b else None


scores = {
    "nutriscore": {**ns_d, "share_de": share(ns_d["counts"]["d"] + ns_d["counts"]["e"], ns_d["known"]),
                   "share_ab": share(ns_d["counts"]["a"] + ns_d["counts"]["b"], ns_d["known"])},
    "nova": {**nova_d, "share_4": share(nova_d["counts"]["4"], nova_d["known"]),
             "share_1": share(nova_d["counts"]["1"], nova_d["known"])},
    "greenscore": {**gs_d, "share_ef": share(gs_d["counts"]["e"] + gs_d["counts"]["f"], gs_d["known"]),
                   "share_ab": share(gs_d["counts"]["a+"] + gs_d["counts"]["a"] + gs_d["counts"]["b"], gs_d["known"])},
}

# ------------------------------------------------------------------ Nutri-Score by food family
fam_of = {c: food_family(p["category"]) for c, p in prods.items()}
by_fam = collections.defaultdict(collections.Counter)
fam_total = collections.Counter()
for c, p in prods.items():
    f = fam_of[c]
    if not f:
        continue
    fam_total[f] += 1
    if p["ns"] in NS:
        by_fam[f][p["ns"]] += 1
families = []
for k, _ in FAMILIES:
    cnt = by_fam[k]
    g = sum(cnt.values())
    families.append({"k": k, "products": fam_total[k], "graded": g, "counts": {x: cnt[x] for x in NS},
                     "share_ab": share(cnt["a"] + cnt["b"], g), "share_de": share(cnt["d"] + cnt["e"], g),
                     "top": max(NS, key=lambda x: cnt[x]) if g else None})
with_cat = sum(fam_total.values())
food_fams = {"with_category": with_cat, "no_category": N - with_cat,
             "families": sorted([f for f in families if f["k"] != "other"], key=lambda f: -(f["share_ab"] or 0)),
             "other": next(f for f in families if f["k"] == "other")}
# a sample of categories per family, to check the keyword grouping by eye (kept out of the page JSON)
cat_counts = collections.Counter(p["category"] for p in prods.values() if p["category"])
check = {k: [c for c, _ in cat_counts.most_common(3000) if food_family(c) == k][:40] for k, _ in FAMILIES}

# ------------------------------------------------------------------ additives
with_ing = [c for c, p in prods.items() if p["has_ing"]]
n_ing = len(with_ing)
has_add = {p for s in contains.values() for p in s}
risk_c = collections.Counter(prods[c]["risk_max"] for c in with_ing)
no_add = sum(1 for c in with_ing if c not in has_add)
risk_split = {"with_ingredients": n_ing, "no_additive": no_add,
              "max_risk": {k: risk_c.get(k, 0) for k in ("none known", "limited", "moderate", "high")}}
# "none known" products split into no additive at all / only additives that no tracked source flags
risk_split["max_risk_none_with_additive"] = risk_split["max_risk"]["none known"] - no_add
risk_split["share_moderate_high"] = share(risk_split["max_risk"]["moderate"] + risk_split["max_risk"]["high"], n_ing)
risk_split["share_high"] = share(risk_split["max_risk"]["high"], n_ing)
risk_split["share_no_additive"] = share(no_add, n_ing)
top_add = []
for a, ps in sorted(contains.items(), key=lambda x: (-len(x[1]), x[0]))[:12]:
    m = adds.get(a, {})
    top_add.append({"code": a, "products": len(ps), "share": share(len(ps), n_ing),
                    "risk": "none" if str(m.get("risk") or "").startswith("none") else m.get("risk"),
                    "classes": m.get("classes") or [],
                    "name": {l: clean(m.get("name" if l == "en" else "name_" + l) or m.get("name") or a)
                             for l in ("en", "fr", "de", "es", "it", "nl", "pl", "pt")}})
top_high = []
for a, ps in sorted(contains.items(), key=lambda x: (-len(x[1]), x[0])):
    m = adds.get(a, {})
    if m.get("risk") == "high":
        top_high.append({"code": a, "products": len(ps),
                         "name": {l: clean(m.get("name" if l == "en" else "name_" + l) or m.get("name") or a)
                                  for l in ("en", "fr", "de", "es", "it", "nl", "pl", "pt")}})
additives = {"split": risk_split, "top": top_add, "top_high": top_high[:5],
             "distinct_in_products": len(contains)}

# ------------------------------------------------------------------ allergens (EU 14, declared by the maker in OFF)
EU14 = ["milk", "gluten", "eggs", "soybeans", "fish", "nuts", "peanuts", "mustard", "sulphur-dioxide-and-sulphites",
        "celery", "crustaceans", "molluscs", "sesame-seeds", "lupin"]
alg_info = [p for p in prods.values() if p["has_alg"]]
ac, tc = collections.Counter(), collections.Counter()
no_alg = 0
for p in alg_info:
    a = set(x.replace("en:", "") for x in (p["allergens"] or []))
    t = set(x.replace("en:", "") for x in (p["traces"] or []))
    for k in EU14:
        if k in a:
            ac[k] += 1
        elif k in t:
            tc[k] += 1
    if not (a & set(EU14)):
        no_alg += 1
allergens = {"with_info": len(alg_info), "none_declared": no_alg,
             "list": sorted([{"k": k, "contains": ac[k], "traces": tc[k]} for k in EU14], key=lambda x: -(x["contains"] + x["traces"]))}

# ------------------------------------------------------------------ plants and own labels (our angle)
plant_prods = collections.defaultdict(set)
for c, pls in made.items():
    for pl in pls:
        plant_prods[pl].add(c)
approved = {pl for pl, i in plant_info.items() if i["kind"] == "approved"}
kind_of = {}
for c, fs in fams.items():
    kinds = {fam_kind(k, n) for k, n in fs.items()} - {None}
    kind_of[c] = kinds
plant_kinds = {}
plant_fams = {}
for pl, ps in plant_prods.items():
    ks, fk = set(), set()
    for c in ps:
        ks |= kind_of.get(c, set())
        fk |= {k for k in fams.get(c, {}) if k not in NOT_A_BRAND}
    plant_kinds[pl] = ks
    plant_fams[pl] = fk
ap = [pl for pl in approved if plant_prods.get(pl)]
multi = [pl for pl in ap if len(plant_fams[pl]) >= 2]
multi5 = [pl for pl in ap if len(plant_fams[pl]) >= 5]
own_and_brand = [pl for pl in ap if "own" in plant_kinds[pl] and plant_kinds[pl] & {"brand", "big"}]
own_and_big = [pl for pl in ap if "own" in plant_kinds[pl] and "big" in plant_kinds[pl]]
# own-label products at an approved plant: is that plant also a plant of other brands?
own_prods = [c for c, ks in kind_of.items() if "own" in ks and made.get(c, set()) & approved]
own_with_brand = [c for c in own_prods if any(plant_kinds[pl] & {"brand", "big"} for pl in made[c] if pl in approved)]
own_with_big = [c for c in own_prods if any("big" in plant_kinds[pl] for pl in made[c] if pl in approved)]
# stricter: the plant also packs an established brand (a brand family with 20 products or more in the graph)
fam_size = collections.Counter(k for fs in fams.values() for k in fs)
plant_estab = {pl: any(fam_kind(k, n) in ("brand", "big") and fam_size[k] >= 20
                       for c in ps for k, n in fams.get(c, {}).items()) for pl, ps in plant_prods.items() if pl in approved}
own_with_estab = [c for c in own_prods if any(plant_estab.get(pl) for pl in made[c] if pl in approved)]
fam_count = collections.Counter(min(len(plant_fams[pl]), 10) for pl in ap)
plants = {
    "approved_with_products": len(ap),
    "multi_brand": len(multi), "multi_brand_share": share(len(multi), len(ap)),
    "five_plus": len(multi5),
    "families_hist": [{"k": k, "plants": fam_count.get(k, 0)} for k in range(0, 11)],
    "own_and_brand_plants": len(own_and_brand), "own_and_big_plants": len(own_and_big),
    "own_label_products": len(own_prods),
    "own_with_brand": len(own_with_brand), "own_with_brand_share": share(len(own_with_brand), len(own_prods)),
    "own_with_big": len(own_with_big), "own_with_big_share": share(len(own_with_big), len(own_prods)),
    "own_with_established": len(own_with_estab), "own_with_established_share": share(len(own_with_estab), len(own_prods)),
    # three disjoint parts of the own-label products, for one segmented bar
    "own_split": {"big": len(own_with_big),
                  "established_only": len(set(own_with_estab) - set(own_with_big)),
                  "neither": len(own_prods) - len(set(own_with_estab) | set(own_with_big))},
}

# own-label products at the plants of each big food group: "plants that pack Lactalis also pack N own-label products"
grp_plants = collections.defaultdict(set)
for c, fs in fams.items():
    for k, n in fs.items():
        if fam_kind(k, n) == "big":
            g = G.family_of(k) if G.FTYPE.get(G.family_of(k)) == "manufacturer" else None
            if g:
                for pl in made.get(c, ()):
                    if pl in approved:
                        grp_plants[g].add(pl)
by_group = []
for g, pls in grp_plants.items():
    own_here = {c for pl in pls for c in plant_prods[pl] if "own" in kind_of.get(c, set())}
    pl_own = [pl for pl in pls if "own" in plant_kinds[pl]]
    by_group.append({"k": g, "name": G.FNAME[g], "plants": len(pls), "plants_with_own": len(pl_own), "own_products": len(own_here)})
by_group.sort(key=lambda x: (-x["own_products"], x["k"]))
plants["by_group"] = by_group[:10]
# the long tail of "other brands" hides own labels missing from the lists (Belle France, Saint Alby, Milfina...):
# the counts against "any brand" or "an established brand" are inflated, so they stay out of the page data
for k in ("own_with_brand", "own_with_brand_share", "own_with_established", "own_with_established_share", "own_split",
          "own_and_brand_plants"):
    plants.pop(k, None)

# ------------------------------------------------------------------ same plant, same Nutri-Score letter?
def pair_stats(groups):
    same = tot = 0
    for cnt in groups:
        n = sum(cnt.values())
        tot += n * (n - 1) // 2
        same += sum(v * (v - 1) // 2 for v in cnt.values())
    return same, tot


graded = {c: p["ns"] for c, p in prods.items() if p["ns"] in NS}
all_cnt = collections.Counter(graded.values())
s_rand, t_rand = pair_stats([all_cnt])
pl_groups = [collections.Counter(graded[c] for c in ps if c in graded) for pl, ps in plant_prods.items() if pl in approved]
s_pl, t_pl = pair_stats(pl_groups)
cat_of = {c: (prods[c]["category"] or "").strip().lower() for c in graded}
cat_groups = collections.defaultdict(collections.Counter)
for c, g in graded.items():
    if cat_of[c]:
        cat_groups[cat_of[c]][g] += 1
s_cat, t_cat = pair_stats(cat_groups.values())
plcat_groups = collections.defaultdict(collections.Counter)
for pl, ps in plant_prods.items():
    if pl not in approved:
        continue
    for c in ps:
        if c in graded and cat_of[c]:
            plcat_groups[(pl, cat_of[c])][graded[c]] += 1
s_plcat, t_plcat = pair_stats(plcat_groups.values())
# same category, different plants = all same-category pairs minus the same-plant ones (a product with two plants is
# counted in both groups: a few pairs, see the totals)
s_cat_other, t_cat_other = s_cat - s_plcat, t_cat - t_plcat

# own label vs brand, same plant and same category: same letter, own label better, own label worse
RANK = {g: i for i, g in enumerate(NS)}  # a = 0 (best)
ob = collections.Counter()
ob_other = collections.Counter()
own_g = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))  # cat -> plant -> letters (own)
brand_g = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
for pl, ps in plant_prods.items():
    if pl not in approved:
        continue
    for c in ps:
        if c not in graded or not cat_of[c]:
            continue
        ks = kind_of.get(c, set())
        if ks == {"own"}:
            own_g[cat_of[c]][pl][graded[c]] += 1
        elif ks == {"big"}:   # brands of the big food groups only: the long tail of "other brands" hides own labels
            brand_g[cat_of[c]][pl][graded[c]] += 1   # missing from the lists (Belle France, Saint Alby, Milfina...)
for cat in own_g:
    if cat not in brand_g:
        continue
    o_all, b_all = collections.Counter(), collections.Counter()
    for pl, oc in own_g[cat].items():
        o_all.update(oc)
    for pl, bc in brand_g[cat].items():
        b_all.update(bc)
    same_plant = collections.Counter()
    for pl, oc in own_g[cat].items():
        bc = brand_g[cat].get(pl)
        if not bc:
            continue
        for go, no in oc.items():
            for gb, nb in bc.items():
                k = "same" if go == gb else "own_better" if RANK[go] < RANK[gb] else "own_worse"
                same_plant[k] += no * nb
    ob.update(same_plant)
    for go, no in o_all.items():
        for gb, nb in b_all.items():
            k = "same" if go == gb else "own_better" if RANK[go] < RANK[gb] else "own_worse"
            ob_other[k] += no * nb
    for k, v in same_plant.items():
        ob_other[k] -= v
ob_t, obo_t = sum(ob.values()), sum(ob_other.values())
sameness = {
    "pairs": [
        {"k": "random", "same": s_rand, "pairs": t_rand, "rate": share(s_rand, t_rand)},
        {"k": "same_category", "same": s_cat_other, "pairs": t_cat_other, "rate": share(s_cat_other, t_cat_other)},
        {"k": "same_plant", "same": s_pl, "pairs": t_pl, "rate": share(s_pl, t_pl)},
        {"k": "same_plant_category", "same": s_plcat, "pairs": t_plcat, "rate": share(s_plcat, t_plcat)},
    ],
    "own_vs_brand": {
        "same_plant": {"pairs": ob_t, **{k: ob.get(k, 0) for k in ("same", "own_better", "own_worse")},
                       "rate_same": share(ob.get("same", 0), ob_t)},
        "other_plants": {"pairs": obo_t, **{k: ob_other.get(k, 0) for k in ("same", "own_better", "own_worse")},
                         "rate_same": share(ob_other.get("same", 0), obo_t)},
    },
}

# ------------------------------------------------------------------ examples: own label and big brand, same plant, same shelf
meta = {}
for fn in ("plants_eu.json", "plants_fr.json"):
    f = os.path.join(ROOT, "data", fn)
    if os.path.exists(f):
        meta.update(json.load(open(f, encoding="utf-8")).get("plants", {}))
PERSONLIKE = {"monique-ranou", "claude-leger", "jean-roze", "capitaine-cook", "fiorini", "pierre-martinet"}
GOOD_IMG = re.compile(r"^https://images\.openfoodfacts\.org/")


def show(c):
    p = prods[c]
    fs = {k: n for k, n in fams.get(c, {}).items() if k not in NOT_A_BRAND}
    return {"code": c, "name": clean(p["name"])[:80], "image": p["image"] or "", "ns": p["ns"] if p["ns"] in NS else "",
            "nova": p["nova"] if p["nova"] in NOVA else None, "brand": clean(next(iter(fs.values()), "")),
            "category": clean(p["category"])}


def ok_prod(c):
    p = prods[c]
    n = clean(p["name"])
    return (GOOD_IMG.match(p["image"] or "") and 4 <= len(n) <= 60 and c in sold_fr and p["ns"] in NS
            and not re.search(r"\d{6,}", n))


pairs = []
seen_cat, seen_plant, seen_fam = set(), set(), collections.Counter()
for pl in sorted(own_and_big, key=lambda x: (-len(plant_fams[x]), x)):
    if plant_info[pl]["country"] != "FR" or pl not in meta:
        continue
    by_cat = collections.defaultdict(lambda: {"own": [], "big": []})
    for c in sorted(plant_prods[pl]):
        if not ok_prod(c) or not prods[c]["category"] or prods[c]["category"].startswith(("en:", "fr:")):
            continue
        ks = kind_of.get(c, set())
        fk = list(fams.get(c, {}).keys())
        if any(k in PERSONLIKE for k in fk):
            continue
        if ks == {"own"}:
            by_cat[prods[c]["category"]]["own"].append(c)
        elif ks == {"big"}:
            by_cat[prods[c]["category"]]["big"].append(c)
    for cat, d in sorted(by_cat.items(), key=lambda x: -cat_counts[x[0]]):
        if not d["own"] or not d["big"] or cat.lower() in seen_cat:
            continue
        o, b = d["own"][0], d["big"][0]
        of, bf = next(iter(fams[o])), next(iter(fams[b]))
        if seen_fam[of] >= 1 or seen_fam[bf] >= 1:
            continue
        pairs.append({"plant": pl, "town": clean(meta[pl].get("town") or "").title(), "country": plant_info[pl]["country"],
                      "category": clean(cat), "family": fam_of.get(o), "own": show(o), "big": show(b)})
        seen_cat.add(cat.lower())
        seen_plant.add(pl)
        seen_fam[of] += 1
        seen_fam[bf] += 1
        break
    if len(pairs) >= 8:
        break

# the demo product of the site: the Lidl Morbier of the verification page (3760074963249, recalled twice, made at
# FR 25.155.001, the plant of the featured recall 17265), the "try an example" of the scan box. Not the barcode of
# recall 17265 itself: that one comes from two plants and its notice concerns only one of them.
demo = [show(c) for c in ["3760074963249"] if c in prods][:1]

# ------------------------------------------------------------------ write
meta_build = {}
try:
    meta_build = json.load(open(os.path.expanduser("~/mina/travail/same-plant-v2/store/build-meta.json")))
except Exception:
    pass
out = {
    "generated": datetime.date.today().isoformat(),
    "source": "Open Food Facts (ODbL), product images CC BY-SA; plant towns: official lists of approved plants; "
              "additive risk levels: Whopakit sourced rating (data/additives_risk.json)",
    "store": {"products": N, "extract": meta_build.get("extract")},
    "products": N,
    "scores": scores,
    "food_families": food_fams,
    "additives": additives,
    "allergens": allergens,
    "plants": plants,
    "sameness": sameness,
    "pairs": pairs,
    "demo": demo[0] if demo else None,
}
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "check-categories.json"), "w", encoding="utf-8") as f:
    json.dump({"families": [[f["k"], f["products"], f["graded"]] for f in families], "sample": check}, f, ensure_ascii=False, indent=1)
print(f"wrote {OUT} ({os.path.getsize(OUT) // 1024} KiB) in {time.time() - t0:.0f}s")
