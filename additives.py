"""Whopakit additives layer: our transparent product score, and read helpers for the API.

Data: Open Food Facts (ODbL) additives and taxonomy; curated sources in data/additives_sources.json;
risk levels and rules in data/additives_risk.json; method in METHOD.md (additives scratch folder).
This is our own score, built from public sources. It is not medical advice.

The helpers take the Q query object of app.py (q(cypher, params) -> list of dict rows) and return plain dicts.
No import of relate here: build.py imports the score functions, app.py can import the helpers.
"""
import json, os, re, statistics

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")

# ------------------------------------------------------------------------------------------------- score
LEVELS = ["none known", "limited", "moderate", "high"]
WEIGHTS = {"nutrition": 0.5, "additives": 0.3, "processing": 0.2}
NUTRI_POINTS = {"a": 100, "b": 75, "c": 50, "d": 25, "e": 0}  # Nutri-Score letter, linear
NOVA_POINTS = {1: 100, 2: 67, 3: 33, 4: 0}  # NOVA group, linear
ADDITIVE_PENALTY = {"high": 50, "moderate": 20, "limited": 5, "none known": 0}  # points taken from 100, floor 0
BANDS = [(80, "very good"), (60, "good"), (40, "average"), (20, "poor"), (0, "very poor")]
MIN_PARTS = 2  # below two known parts, no score ("not enough data")


def band(score):
    if score is None:
        return ""
    for lo, name in BANDS:
        if score >= lo:
            return name
    return BANDS[-1][1]


def score_parts(nutriscore, nova, additive_risks, has_ingredients):
    """nutriscore: 'a'..'e' or ''; nova: 1..4 or None; additive_risks: list of risk levels of the product's additives
    (one per distinct additive); has_ingredients: True when Open Food Facts has an ingredient list (else additives
    are unknown, not absent). Returns a dict with the three parts, the score and its band."""
    nutrition = NUTRI_POINTS.get((nutriscore or "").lower())
    processing = NOVA_POINTS.get(nova) if nova else None
    additives = max(0, 100 - sum(ADDITIVE_PENALTY.get(r, 0) for r in additive_risks)) if has_ingredients else None
    parts = {"nutrition": nutrition, "additives": additives, "processing": processing}
    known = {k: v for k, v in parts.items() if v is not None}
    score = None
    if len(known) >= MIN_PARTS:
        score = round(sum(WEIGHTS[k] * v for k, v in known.items()) / sum(WEIGHTS[k] for k in known))
    return {"score": score, "band": band(score), "parts": parts, "parts_known": len(known),
            "missing": [k for k, v in parts.items() if v is None]}


SCORE_METHOD = {
    "name": "Whopakit score (our own, sourced, not medical advice)",
    "weights": WEIGHTS, "nutrition_points": NUTRI_POINTS, "processing_points": {str(k): v for k, v in NOVA_POINTS.items()},
    "additive_penalty": ADDITIVE_PENALTY,
    "rule": "score = weighted mean of the known parts (weights renormalised); at least 2 of the 3 parts must be known",
    "bands": [{"from": lo, "label": name} for lo, name in BANDS],
    "data": "Open Food Facts (ODbL): Nutri-Score, NOVA, ingredients and additives",
}


# ------------------------------------------------------------------------------------------------- reference data
_ref = {}


def load_reference():
    """Reference JSON files (cached). Returns (ref, risk, sources) dicts keyed by additive code or source id."""
    if not _ref:
        ref = json.load(open(os.path.join(DATA, "additives_ref.json"), encoding="utf-8"))
        risk = json.load(open(os.path.join(DATA, "additives_risk.json"), encoding="utf-8"))
        src = json.load(open(os.path.join(DATA, "additives_sources.json"), encoding="utf-8"))
        _ref.update(ref=ref, risk=risk, sources={s["id"]: s for s in src["sources"]})
    return _ref["ref"], _ref["risk"], _ref["sources"]


def canonical_code(e_code):
    """'e250', 'E250', 'en:e250', 'E 250' -> 'E250'; 'e322i' -> 'E322i'; other taxonomy keys are kept as is."""
    s = (e_code or "").strip()
    s = s.split(":", 1)[1] if ":" in s else s
    s = re.sub(r"\s+", "", s)
    m = re.match(r"^[eE](\d+[a-zA-Z]*)$", s)
    return "E" + m.group(1).lower() if m else s.lower()


LANGS = ("en", "fr", "de", "es", "it", "pl", "nl", "pt")


def _lang(lang):
    lang = (lang or "en").lower()[:2]
    return lang if lang in LANGS else "en"


def _name_expr(var, lang):
    """Cypher expression for the additive name in a language, falling back to English."""
    if lang == "en":
        return f"{var}.name"
    return f"coalesce({var}.name_{lang}, {var}.name)"


# ------------------------------------------------------------------------------------------------- helpers
def product_additives(q, code, lang="en"):
    """Additives of one product with name, risk level, reasons and sources, plus the product's score and its parts."""
    lang = _lang(lang)
    code = (code or "").strip()
    prod = q("""
MATCH (p:Product {code: $code})
RETURN p.code AS code, p.name AS name, p.nutriscore AS nutriscore, p.nova AS nova,
       p.has_ingredients AS has_ingredients, p.additives_n AS additives_n, p.additive_risk_max AS risk_max,
       p.our_score AS score, p.our_score_band AS band, p.our_score_nutrition AS nutrition,
       p.our_score_additives AS additives, p.our_score_processing AS processing, p.our_score_parts AS parts_known,
       p.palm_oil AS palm_oil, p.vegan AS vegan, p.vegetarian AS vegetarian""", {"code": code})
    if not prod:
        return None
    rows = q(f"""
MATCH (p:Product {{code: $code}})-[:CONTAINS]->(a:Additive)
OPTIONAL MATCH (a)-[e:EVIDENCE]->(s:Source)
WITH a, e, s ORDER BY s.year DESC
WITH a, collect(CASE WHEN s IS NULL THEN NULL ELSE {{id: s.id, title: s.title, year: s.year, url: s.url, kind: s.kind,
       body: s.body, finding: s.finding, role: e.role}} END) AS sources
RETURN a.code AS code, {_name_expr('a', lang)} AS name, a.risk AS risk, a.risk_rank AS rank, a.classes AS classes,
       a.reasons AS reasons, a.efsa_url AS efsa_url, a.n_products AS n_products, sources
ORDER BY rank DESC, code""", {"code": code})
    p = prod[0]
    for r in rows:
        r["sources"] = [s for s in r["sources"] if s]
    counts = {lvl: sum(1 for r in rows if r["risk"] == lvl) for lvl in LEVELS}
    known = bool(p.get("has_ingredients"))
    return {"product": p["code"], "name": p["name"],
            "additives_known": known,
            "note": None if known else "No ingredient list in Open Food Facts: additives unknown, not absent.",
            "additives": rows, "by_risk": counts, "risk_max": p.get("risk_max") or None,
            "score": {"value": p.get("score"), "band": p.get("band") or None, "parts_known": p.get("parts_known"),
                      "parts": {"nutrition": p.get("nutrition"), "additives": p.get("additives"),
                                "processing": p.get("processing")},
                      "inputs": {"nutriscore": p.get("nutriscore") or None, "nova": p.get("nova"),
                                 "additives_n": p.get("additives_n")},
                      "method": SCORE_METHOD},
            "analysis": {"palm_oil": p.get("palm_oil") or None, "vegan": p.get("vegan") or None,
                         "vegetarian": p.get("vegetarian") or None}}


def _median_share(q, min_info):
    rows = q("""
MATCH (pl:Plant)
WHERE pl.add_info_n >= $min
RETURN pl.add_risky_share AS share, pl.score_avg AS score""", {"min": min_info})
    shares = sorted(r["share"] for r in rows if r["share"] is not None)
    scores = sorted(r["score"] for r in rows if r["score"] is not None)
    return shares, scores


def plant_additives(q, plant_code, lang="en", min_info=5):
    """Additive profile of a plant: share of its products (with a known ingredient list) containing at least one
    additive rated moderate or high, top additives, our score average, and comparison with the median plant
    (plants with at least `min_info` products with a known ingredient list)."""
    lang = _lang(lang)
    code = (plant_code or "").strip().upper()
    info = q("""
MATCH (pl:Plant {code: $code})
RETURN pl.code AS code, pl.country AS country, pl.n_products AS products, pl.add_info_n AS with_info,
       pl.add_risky_n AS risky, pl.add_high_n AS high, pl.add_risky_share AS share,
       pl.score_n AS scored, pl.score_avg AS score_avg""", {"code": code})
    if not info:
        return None
    pl = info[0]
    top = q(f"""
MATCH (pl:Plant {{code: $code}})<-[:MADE_AT]-(p:Product)-[:CONTAINS]->(a:Additive)
RETURN a.code AS code, {_name_expr('a', lang)} AS name, a.risk AS risk, a.risk_rank AS rank,
       count(DISTINCT p) AS products
ORDER BY products DESC, rank DESC LIMIT 15""", {"code": code})
    levels = q("""
MATCH (pl:Plant {code: $code})<-[:MADE_AT]-(p:Product)
WHERE p.has_ingredients
RETURN p.additive_risk_max AS risk, count(DISTINCT p) AS n""", {"code": code})
    by_level = {lvl: 0 for lvl in LEVELS}
    for r in levels:
        by_level[r["risk"] or "none known"] = by_level.get(r["risk"] or "none known", 0) + r["n"]
    shares, scores = _median_share(q, min_info)
    med = statistics.median(shares) if shares else None
    med_score = statistics.median(scores) if scores else None
    share = pl.get("share")
    pct = None
    if share is not None and shares:
        pct = round(100 * sum(1 for s in shares if s < share) / len(shares))
    comparable = (pl.get("with_info") or 0) >= min_info
    return {"plant": pl["code"], "country": pl["country"], "products": pl["products"],
            "with_ingredient_list": pl.get("with_info") or 0,
            "with_moderate_or_high": pl.get("risky") or 0, "with_high": pl.get("high") or 0,
            "share_moderate_or_high": share, "by_risk_max": by_level, "top_additives": top,
            "score_avg": pl.get("score_avg"), "scored_products": pl.get("scored") or 0,
            "comparison": {"median_plant_share": med, "median_plant_score_avg": med_score,
                           "plants_compared": len(shares), "min_products_with_info": min_info,
                           "comparable": comparable,
                           "percentile": pct if comparable else None,
                           "ratio_to_median": round(share / med, 2) if comparable and share is not None and med else None},
            "note": "Share among products whose ingredient list is known in Open Food Facts; association with the "
                    "plant comes from the health mark printed on the pack."}


def additive_detail(q, e_code, lang="en"):
    """One additive: names, classes, risk level and reasons, sources, and how many products and plants use it."""
    lang = _lang(lang)
    code = canonical_code(e_code)
    rows = q("""
MATCH (a:Additive {code: $code})
RETURN a.code AS code, a.name AS name, a.name_fr AS name_fr, a.name_de AS name_de, a.name_es AS name_es,
       a.name_it AS name_it, a.name_pl AS name_pl, a.name_nl AS name_nl, a.name_pt AS name_pt,
       a.classes AS classes, a.risk AS risk, a.risk_rank AS rank, a.reasons AS reasons, a.efsa_url AS efsa_url,
       a.efsa_adi AS efsa_adi, a.n_products AS products, a.n_plants AS plants""", {"code": code})
    if not rows:
        return None
    a = rows[0]
    names = {lg: a.pop("name" if lg == "en" else "name_" + lg) for lg in LANGS}
    a["names"] = {k: v for k, v in names.items() if v}
    a["name"] = a["names"].get(lang) or a["names"].get("en")
    a["sources"] = q("""
MATCH (a:Additive {code: $code})-[e:EVIDENCE]->(s:Source)
RETURN s.id AS id, s.title AS title, s.year AS year, s.url AS url, s.kind AS kind, s.body AS body,
       s.journal AS journal, s.finding AS finding, e.role AS role, e.signal AS signal
ORDER BY CASE e.role WHEN 'concern' THEN 0 ELSE 1 END, s.year DESC""", {"code": code})
    a["top_plants"] = q("""
MATCH (a:Additive {code: $code})<-[:CONTAINS]-(p:Product)-[:MADE_AT]->(pl:Plant)
RETURN pl.code AS plant, pl.country AS country, count(DISTINCT p) AS products
ORDER BY products DESC LIMIT 10""", {"code": code})
    a["by_country"] = q("""
MATCH (a:Additive {code: $code})<-[:CONTAINS]-(p:Product)-[:MADE_AT]->(pl:Plant)
RETURN pl.country AS country, count(DISTINCT p) AS products
ORDER BY products DESC LIMIT 12""", {"code": code})
    try:
        _, risk, _ = load_reference()
        extra = risk["additives"].get(code, {})
        if extra.get("dropped_taxonomy_flag"):
            a["dropped_taxonomy_flag"] = extra["dropped_taxonomy_flag"]
    except (OSError, KeyError, ValueError):
        pass
    return a
