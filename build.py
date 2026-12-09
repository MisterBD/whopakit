"""Build the Same Plant Relate store from Open Food Facts + RappelConso.

Usage: RELATE_TELEMETRY=0 python build.py [extract.tsv.gz]

Inputs, all in data/extract/: off-plants-extract-v2.tsv.gz (Open Food Facts products with an EU plant code),
rappelconso.json.gz (RappelConso notices) and, optional, off-scores.tsv.gz (Nutri-Score, NOVA, Green-Score,
allergens; made by scripts/extract_scores.py). Output: store/sameplant.rl, or the path in SP_STORE_OUT.
"""
import csv, gzip, json, os, re, sys, time, unicodedata, collections

os.environ.setdefault("RELATE_TELEMETRY", "0")
import relate

HERE = os.path.dirname(os.path.abspath(__file__))
PREP = os.path.join(HERE, "data", "extract")
STORE = os.environ.get("SP_STORE_OUT") or os.path.join(HERE, "store", "sameplant.rl")
SCORES = os.path.join(PREP, "off-scores.tsv.gz")  # Nutri-Score, NOVA, Green-Score, allergens (extract_scores.py)
BATCH = 5000

csv.field_size_limit(sys.maxsize)

# ---------------------------------------------------------------- normalisation
SUFFIX = r"(?:ce|ec|eg|ek|ey|es|eu|ue|eb|ez|we|ef|ev|eo|ee|eü)"
FR_RE = re.compile(r"(?<![0-9a-z])(?:fr[\s.\-_]*)?(\d{2}|2a|2b)[\s.\-_]*(\d{3})[\s.\-_]*(\d{3})(?![0-9])")
EMB_RE = re.compile(r"emb[\s.\-_]*([0-9][0-9ab][0-9]{3}[a-z]?)(?![0-9a-z])")
GEN_RE = re.compile(r"^([a-z]{2})[\s.\-_/]+([a-z0-9][a-z0-9\s.\-_/]*?)[\s.\-_/]+" + SUFFIX + r"$")


def normalize_plant_code(raw):
    """Return list of (key, country, kind) found in a raw health mark string."""
    if not raw:
        return []
    s = raw.strip().lower()
    out = []
    for m in EMB_RE.finditer(s):
        out.append(("EMB-" + m.group(1).upper(), "FR", "packager"))
    s2 = EMB_RE.sub(" ", s)
    for m in FR_RE.finditer(s2):
        out.append((f"FR-{m.group(1).upper()}-{m.group(2)}-{m.group(3)}", "FR", "approved"))
    if not out:
        m = GEN_RE.match(s2.strip())
        if m:
            num = re.sub(r"[\s.\-_/]+", "-", m.group(2)).strip("-").upper()
            cc = m.group(1).upper()
            out.append((f"{cc}-{num}", cc, "approved"))
    seen, res = set(), []
    for k in out:
        if k[0] not in seen:
            seen.add(k[0]); res.append(k)
    return res


def slug(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


FAMILIES = ["aldi", "lidl", "carrefour", "auchan", "leclerc", "intermarche", "casino", "monoprix",
            "systeme-u", "tesco", "sainsbury-s", "asda", "morrisons", "waitrose", "edeka", "rewe", "penny",
            "netto", "kaufland", "spar", "coop", "albert-heijn", "jumbo", "delhaize", "mercadona", "hacendado",
            "eroski", "dia", "esselunga", "conad", "billa", "hofer", "migros", "lactalis", "danone", "nestle",
            "arla", "muller"]
EXTRA_ALIAS = {"e-leclerc": "leclerc", "marque-repere": "leclerc", "u": "systeme-u", "les-produits-u": "systeme-u",
               "produits-u": "systeme-u", "u-bio": "systeme-u", "sainsburys": "sainsbury-s", "sainsbury": "sainsbury-s",
               "mueller": "muller", "milbona": "lidl", "ah": "albert-heijn", "carrefour-bio": "carrefour"}
FAMILY_NAMES = {"aldi": "Aldi", "lidl": "Lidl", "carrefour": "Carrefour", "auchan": "Auchan", "leclerc": "E.Leclerc",
                "intermarche": "Intermarché", "casino": "Casino", "monoprix": "Monoprix", "systeme-u": "Système U",
                "tesco": "Tesco", "sainsbury-s": "Sainsbury's", "asda": "Asda", "morrisons": "Morrisons",
                "waitrose": "Waitrose", "edeka": "Edeka", "rewe": "Rewe", "penny": "Penny", "netto": "Netto",
                "kaufland": "Kaufland", "spar": "Spar", "coop": "Coop", "albert-heijn": "Albert Heijn",
                "jumbo": "Jumbo", "delhaize": "Delhaize", "mercadona": "Mercadona", "hacendado": "Hacendado",
                "eroski": "Eroski", "dia": "Dia", "esselunga": "Esselunga", "conad": "Conad", "billa": "Billa",
                "hofer": "Hofer", "migros": "Migros", "lactalis": "Lactalis", "danone": "Danone", "nestle": "Nestlé",
                "arla": "Arla", "muller": "Müller"}


def family_of(key):
    if key in EXTRA_ALIAS:
        return EXTRA_ALIAS[key]
    for f in FAMILIES:
        if key == f or key.startswith(f + "-"):
            return f
    return key


ISO = {"france": "FR", "germany": "DE", "spain": "ES", "italy": "IT", "belgium": "BE", "netherlands": "NL",
       "switzerland": "CH", "united-kingdom": "GB", "portugal": "PT", "austria": "AT", "poland": "PL",
       "luxembourg": "LU", "ireland": "IE", "denmark": "DK", "sweden": "SE", "finland": "FI", "norway": "NO",
       "czech-republic": "CZ", "slovakia": "SK", "hungary": "HU", "romania": "RO", "bulgaria": "BG",
       "greece": "GR", "croatia": "HR", "slovenia": "SI", "serbia": "RS", "lithuania": "LT", "latvia": "LV",
       "estonia": "EE", "cyprus": "CY", "malta": "MT", "united-states": "US", "canada": "CA", "morocco": "MA",
       "algeria": "DZ", "tunisia": "TN", "reunion": "RE", "martinique": "MQ", "guadeloupe": "GP",
       "french-guiana": "GF", "new-caledonia": "NC", "french-polynesia": "PF", "australia": "AU",
       "russia": "RU", "ukraine": "UA", "turkey": "TR", "israel": "IL", "japan": "JP", "china": "CN",
       "brazil": "BR", "mexico": "MX", "south-africa": "ZA", "india": "IN", "monaco": "MC", "andorra": "AD",
       "bosnia-and-herzegovina": "BA", "north-macedonia": "MK", "albania": "AL", "montenegro": "ME",
       "iceland": "IS", "lebanon": "LB", "senegal": "SN", "cote-d-ivoire": "CI", "mayotte": "YT",
       "saint-pierre-and-miquelon": "PM", "hong-kong": "HK", "singapore": "SG", "thailand": "TH",
       "united-arab-emirates": "AE", "saudi-arabia": "SA", "argentina": "AR", "chile": "CL", "colombia": "CO",
       "belarus": "BY", "moldova": "MD", "georgia": "GE", "armenia": "AM", "kosovo": "XK", "new-zealand": "NZ",
       "egypt": "EG", "world": None, "republique-tcheque": "CZ", "czechia": "CZ", "the-netherlands": "NL",
       "vietnam": "VN", "south-korea": "KR", "philippines": "PH", "indonesia": "ID", "malaysia": "MY", "iraq": "IQ",
       "kuwait": "KW", "qatar": "QA", "bahrain": "BH", "oman": "OM", "jordan": "JO", "liechtenstein": "LI",
       "san-marino": "SM", "gibraltar": "GI", "jersey": "JE", "guernsey": "GG", "isle-of-man": "IM",
       "faroe-islands": "FO", "greenland": "GL", "cameroon": "CM", "gabon": "GA", "madagascar": "MG",
       "mauritius": "MU", "nigeria": "NG", "ghana": "GH", "kenya": "KE", "peru": "PE", "ecuador": "EC",
       "uruguay": "UY", "venezuela": "VE", "cuba": "CU", "dominican-republic": "DO", "haiti": "HT",
       "kazakhstan": "KZ", "uzbekistan": "UZ", "azerbaijan": "AZ", "taiwan": "TW", "pakistan": "PK",
       "bangladesh": "BD", "sri-lanka": "LK", "nepal": "NP", "mali": "ML", "burkina-faso": "BF", "benin": "BJ",
       "togo": "TG", "guinea": "GN", "congo": "CG", "democratic-republic-of-the-congo": "CD", "libya": "LY",
       "syria": "SY", "iran": "IR", "afghanistan": "AF", "mongolia": "MN", "cambodia": "KH", "laos": "LA",
       "myanmar": "MM", "fiji": "FJ", "wallis-and-futuna": "WF", "saint-martin": "MF",
       "saint-barthelemy": "BL", "sint-maarten": "SX", "curacao": "CW", "aruba": "AW"}


def country_of(tag):
    if not tag.startswith("en:"):
        return None
    s = tag[3:]
    if s in ISO:
        c = ISO[s]
        return (c, s.replace("-", " ").title()) if c else None
    return None  # only recognised countries: OFF also holds free-text tags (en:angleterre, en:international...)


def grade(v, allowed):
    """Keep a real grade only ('unknown', 'not-applicable' and blanks become '')."""
    v = (v or "").strip().lower()
    return v if v and v in allowed and len(v) == 1 else ""


# The 14 allergens EU law requires on labels (Regulation 1169/2011, Annex II), as Open Food Facts tags them.
EU14 = ("milk", "gluten", "eggs", "soybeans", "fish", "nuts", "peanuts", "mustard", "sulphur-dioxide-and-sulphites",
        "celery", "crustaceans", "molluscs", "sesame-seeds", "lupin")


def eu14(field):
    tags = {t.strip() for t in (field or "").split(",")}
    return [a for a in EU14 if "en:" + a in tags]


def merge_scores(products):
    """Side file from extract_scores.py: NOVA group, Green-Score grade, allergens. Missing file: nothing to merge."""
    if not os.path.exists(SCORES):
        print("scores: none")
        return
    n = 0
    with gzip.open(SCORES, "rt", encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            p = products.get(row["code"])
            if not p:
                continue
            n += 1
            if not p["nutriscore"]:
                p["nutriscore"] = grade(row.get("nutriscore_grade"), "abcde")
            nova = (row.get("nova_group") or "").strip()
            p["nova"] = int(float(nova)) if nova.replace(".", "", 1).isdigit() and 1 <= float(nova) <= 4 else None
            g = (row.get("environmental_score_grade") or "").strip().lower()
            p["greenscore"] = "a+" if g in ("a-plus", "a+") else grade(g, "abcdef")
            p["allergens"] = eu14(row.get("allergens"))
            p["traces"] = eu14(row.get("traces_tags"))
            p["has_allergen_info"] = bool(p["allergens"] or p["traces"])
    print("scores merged:", n)


# ---------------------------------------------------------------- load
def pick_extract():
    if len(sys.argv) > 1:
        return sys.argv[1]
    return os.path.join(PREP, "off-plants-extract-v2.tsv.gz")


def main():
    t0 = time.time()
    src = pick_extract()
    print("extract:", src)
    products, plants, brands, families, countries = {}, {}, {}, {}, {}
    made_at, has_brand, in_family, sold_in = set(), set(), set(), set()
    with gzip.open(src, "rt", encoding="utf-8", errors="replace") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            code = (row.get("code") or "").strip()
            pk = (row.get("plant_keys") or "").strip()
            if not code or not pk:
                continue
            keys = []
            for item in pk.split(","):
                if "|" in item:
                    k, kind = item.split("|", 1)
                    keys.append((k, kind))
            if not keys:
                continue
            name = (row.get("product_name") or "").strip() or code
            products[code] = {"code": code, "name": name[:160], "image": (row.get("image_small_url") or "").strip(),
                              "nutriscore": grade(row.get("nutriscore_grade"), "abcde"),
                              "category": (row.get("main_category_en") or "").strip(),
                              "nova": None, "greenscore": "", "allergens": [], "traces": [],
                              "has_allergen_info": False}
            for k, kind in keys:
                if k not in plants:
                    cc = "FR" if k.startswith("EMB-") else k.split("-")[0]
                    plants[k] = {"code": k, "country": cc, "kind": kind}
                made_at.add((code, k))
            names = {slug(n): n.strip() for n in (row.get("brands") or "").split(",") if n.strip()}
            for t in (row.get("brands_tags") or "").split(","):
                t = t.strip()
                if not t:
                    continue
                if t.startswith("xx:"):
                    t = t[3:]
                key = slug(t)
                if not key:
                    continue
                if key not in brands:
                    brands[key] = {"key": key, "name": names.get(key) or t.replace("-", " ").title()}
                    fk = family_of(key)
                    if fk not in families:
                        families[fk] = {"key": fk, "name": FAMILY_NAMES.get(fk) or brands[key]["name"]}
                    in_family.add((key, fk))
                has_brand.add((code, key))
            for t in (row.get("countries_tags") or "").split(","):
                c = country_of(t.strip())
                if c:
                    countries.setdefault(c[0], {"code": c[0], "name": c[1]})
                    sold_in.add((code, c[0]))
    print(f"parsed OFF in {time.time()-t0:.1f}s: {len(products)} products, {len(plants)} plants")

    # ---- recalls
    rc = os.path.join(PREP, "rappelconso.json.gz")
    recs = json.load(gzip.open(rc, "rt", encoding="utf-8") if os.path.exists(rc) else open(os.path.join(PREP, "rappelconso.json"), encoding="utf-8"))
    latest = {}
    for r in recs:
        k = r.get("numero_fiche") or r.get("id")
        if k not in latest or (r.get("numero_version") or 0) > (latest[k].get("numero_version") or 0):
            latest[k] = r
    by_stripped = {c.lstrip("0"): c for c in products}
    recalls, recalls_prod, recalls_plant = {}, set(), set()
    for r in latest.values():
        rid = str(r.get("id"))
        gt = set()
        for ident in r.get("identification_produits") or []:
            g = re.sub(r"\D", "", str(ident).split("$")[0])
            if len(g) >= 8 and g.lstrip("0") in by_stripped:
                gt.add(by_stripped[g.lstrip("0")])
        pls = []
        for k, cc, kind in normalize_plant_code(r.get("marque_salubrite") or ""):
            if k in plants:
                pls.append(k)
        if not gt and not pls:
            continue
        imgs = re.split(r"[\s|]+", (r.get("liens_vers_les_images") or "").strip())
        title = " ".join(x for x in [(r.get("marque_produit") or "").strip(),
                                      (r.get("modeles_ou_references") or "").strip()] if x)
        recalls[rid] = {"id": rid, "date": (r.get("date_publication") or "")[:10],
                        "title": (title or r.get("libelle") or "")[:200], "reason": (r.get("motif_rappel") or "")[:400],
                        "risk": (r.get("risques_encourus") or "")[:300], "url": r.get("lien_vers_la_fiche_rappel") or "",
                        "image": imgs[0] if imgs and imgs[0] else "", "brand": (r.get("marque_produit") or "")[:80],
                        "category": r.get("sous_categorie_produit") or "",
                        "health_mark": (r.get("marque_salubrite") or "")[:60],
                        "distributors": (r.get("distributeurs") or "").replace("¤", ", ")[:200]}
        for c in gt:
            recalls_prod.add((rid, c))
        for k in pls:
            recalls_plant.add((rid, k))
    print(f"recalls linked: {len(recalls)} ({len(recalls_prod)} to products, {len(recalls_plant)} to plants)")

    # ---- precompute plant + recall stats (python, from the same edge lists)
    prod_brands = collections.defaultdict(set)
    for c, b in has_brand:
        prod_brands[c].add(b)
    fam_of = dict(in_family)
    prod_countries = collections.defaultdict(set)
    for c, k in sold_in:
        prod_countries[c].add(k)
    plant_prods = collections.defaultdict(set)
    for c, k in made_at:
        plant_prods[k].add(c)
    plant_recalls = collections.defaultdict(set)
    for rid, k in recalls_plant:
        plant_recalls[k].add(rid)
    for k, pl in plants.items():
        ps = plant_prods[k]
        bs = set().union(*(prod_brands[c] for c in ps)) if ps else set()
        fs = {fam_of[b] for b in bs}
        cs = set().union(*(prod_countries[c] for c in ps)) if ps else set()
        pl.update(n_products=len(ps), n_brands=len(bs), n_families=len(fs), n_countries=len(cs),
                  n_recalls=len(plant_recalls[k]))
    rec_plants = collections.defaultdict(set)
    for rid, k in recalls_plant:
        rec_plants[rid].add(k)
    rec_prods = collections.defaultdict(set)
    for rid, c in recalls_prod:
        rec_prods[rid].add(c)
    for rid, rc in recalls.items():
        sib = set()
        for k in rec_plants[rid]:
            sib |= plant_prods[k]
        sib -= rec_prods[rid]
        fs = {fam_of[b] for c in sib for b in prod_brands[c]}
        cs = set().union(*(prod_countries[c] for c in sib)) if sib else set()
        rc.update(n_siblings=len(sib), n_sibling_families=len(fs), n_sibling_countries=len(cs),
                  n_recalled_products=len(rec_prods[rid]))

    merge_scores(products)
    # ---- write store
    os.makedirs(os.path.dirname(STORE), exist_ok=True)
    for ext in ("", "-wal", "-shm", ".lock"):
        p = STORE + ext
        if os.path.exists(p):
            os.remove(p)
    db = relate.connect(STORE)
    for q in ["CREATE CONSTRAINT product_code IF NOT EXISTS FOR (n:Product) REQUIRE n.code IS UNIQUE",
              "CREATE CONSTRAINT plant_code IF NOT EXISTS FOR (n:Plant) REQUIRE n.code IS UNIQUE",
              "CREATE CONSTRAINT brand_key IF NOT EXISTS FOR (n:Brand) REQUIRE n.key IS UNIQUE",
              "CREATE CONSTRAINT family_key IF NOT EXISTS FOR (n:BrandFamily) REQUIRE n.key IS UNIQUE",
              "CREATE CONSTRAINT country_code IF NOT EXISTS FOR (n:Country) REQUIRE n.code IS UNIQUE",
              "CREATE CONSTRAINT recall_id IF NOT EXISTS FOR (n:Recall) REQUIRE n.id IS UNIQUE"]:
        db.execute(q)

    def load(cypher, rows, label):
        t = time.time()
        rows = list(rows)
        for i in range(0, len(rows), BATCH):
            db.execute(cypher, {"rows": rows[i:i + BATCH]})
        print(f"  {label}: {len(rows)} in {time.time()-t:.1f}s")

    load("UNWIND $rows AS r MERGE (n:Product {code: r.code}) SET n.name = r.name, n.image = r.image, "
         "n.nutriscore = r.nutriscore, n.category = r.category, n.nova = r.nova, n.greenscore = r.greenscore, "
         "n.allergens = r.allergens, n.traces = r.traces, n.has_allergen_info = r.has_allergen_info", products.values(), "Product")
    load("UNWIND $rows AS r MERGE (n:Plant {code: r.code}) SET n.country = r.country, n.kind = r.kind, "
         "n.n_products = r.n_products, n.n_brands = r.n_brands, n.n_families = r.n_families, "
         "n.n_countries = r.n_countries, n.n_recalls = r.n_recalls", plants.values(), "Plant")
    load("UNWIND $rows AS r MERGE (n:Brand {key: r.key}) SET n.name = r.name", brands.values(), "Brand")
    load("UNWIND $rows AS r MERGE (n:BrandFamily {key: r.key}) SET n.name = r.name", families.values(), "BrandFamily")
    load("UNWIND $rows AS r MERGE (n:Country {code: r.code}) SET n.name = r.name", countries.values(), "Country")
    load("UNWIND $rows AS r MERGE (n:Recall {id: r.id}) SET n.date = r.date, n.title = r.title, n.reason = r.reason, "
         "n.risk = r.risk, n.url = r.url, n.image = r.image, n.brand = r.brand, n.category = r.category, "
         "n.health_mark = r.health_mark, n.distributors = r.distributors, n.n_siblings = r.n_siblings, "
         "n.n_sibling_families = r.n_sibling_families, n.n_sibling_countries = r.n_sibling_countries, "
         "n.n_recalled_products = r.n_recalled_products", recalls.values(), "Recall")
    load("UNWIND $rows AS r MATCH (a:Product {code: r.a}) MATCH (b:Plant {code: r.b}) CREATE (a)-[:MADE_AT]->(b)",
         ({"a": a, "b": b} for a, b in made_at), "MADE_AT")
    load("UNWIND $rows AS r MATCH (a:Product {code: r.a}) MATCH (b:Brand {key: r.b}) CREATE (a)-[:HAS_BRAND]->(b)",
         ({"a": a, "b": b} for a, b in has_brand), "HAS_BRAND")
    load("UNWIND $rows AS r MATCH (a:Brand {key: r.a}) MATCH (b:BrandFamily {key: r.b}) CREATE (a)-[:IN_FAMILY]->(b)",
         ({"a": a, "b": b} for a, b in in_family), "IN_FAMILY")
    load("UNWIND $rows AS r MATCH (a:Product {code: r.a}) MATCH (b:Country {code: r.b}) CREATE (a)-[:SOLD_IN]->(b)",
         ({"a": a, "b": b} for a, b in sold_in), "SOLD_IN")
    load("UNWIND $rows AS r MATCH (a:Recall {id: r.a}) MATCH (b:Product {code: r.b}) CREATE (a)-[:RECALLS]->(b)",
         ({"a": a, "b": b} for a, b in recalls_prod), "RECALLS")
    load("UNWIND $rows AS r MATCH (a:Recall {id: r.a}) MATCH (b:Plant {code: r.b}) CREATE (a)-[:AT_PLANT]->(b)",
         ({"a": a, "b": b} for a, b in recalls_plant), "AT_PLANT")
    for q in ["CREATE INDEX plant_kind IF NOT EXISTS FOR (n:Plant) ON (n.kind)",
              "CREATE FULLTEXT INDEX product_text IF NOT EXISTS FOR (n:Product) ON EACH [n.name]",
              "CREATE FULLTEXT INDEX family_text IF NOT EXISTS FOR (n:BrandFamily) ON EACH [n.name]"]:
        try:
            db.execute(q)
        except Exception as e:
            print("index skipped:", q, e)
    n_nodes = len(products) + len(plants) + len(brands) + len(families) + len(countries) + len(recalls)
    n_rels = len(made_at) + len(has_brand) + len(in_family) + len(sold_in) + len(recalls_prod) + len(recalls_plant)
    db.close()
    size = sum(os.path.getsize(os.path.join(os.path.dirname(STORE), f)) for f in os.listdir(os.path.dirname(STORE))
               if f.startswith(os.path.basename(STORE)))
    meta = {"extract": os.path.basename(src), "nodes": n_nodes, "relationships": n_rels,
            "size_mb": round(size / 1e6, 1), "build_seconds": round(time.time() - t0, 1),
            "products": len(products), "plants": len(plants), "brands": len(brands), "families": len(families),
            "countries": len(countries), "recalls": len(recalls)}
    json.dump(meta, open(os.path.join(os.path.dirname(STORE), "build-meta.json"), "w"), indent=1)
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
