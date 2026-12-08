#!/usr/bin/env python3
"""Same Plant galaxy export: the most connected EU-approved plants, their brand families and sale countries.

Writes static/galaxy/galaxy.json, consumed by static/galaxy/index.html (sigma.js + graphology).
Computed tonight straight from the Open Food Facts extract (TSV) so it never locks the Relate store.

Equivalent Cypher on the Relate store (model: (Product)-[:MADE_AT]->(Plant),
(Product)-[:HAS_BRAND]->(Brand)-[:IN_FAMILY]->(BrandFamily), (Product)-[:SOLD_IN]->(Country)):

    // 1. the ~400 approved plants linking the most brand families
    MATCH (pl:Plant {kind: 'approved'})<-[:MADE_AT]-(p:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
    WITH pl, count(DISTINCT f) AS n_families, count(DISTINCT p) AS n_products
    ORDER BY n_families DESC, n_products DESC
    LIMIT 400
    // 2. plant -> family edges weighted by product count
    MATCH (pl)<-[:MADE_AT]-(p:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
    WITH pl, n_families, n_products, f, count(DISTINCT p) AS w
    WITH pl, n_families, n_products, collect({family: f.key, name: f.name, type: f.type, products: w}) AS families
    // 3. plant -> country edges
    OPTIONAL MATCH (pl)<-[:MADE_AT]-(p2:Product)-[:SOLD_IN]->(c:Country)
    WITH pl, n_families, n_products, families, c, count(DISTINCT p2) AS wc
    WITH pl, n_families, n_products, families,
         collect(CASE WHEN c IS NULL THEN NULL ELSE {country: c.code, products: wc} END) AS countries
    // 4. three product pictures
    OPTIONAL MATCH (pl)<-[:MADE_AT]-(p3:Product) WHERE p3.image <> ''
    WITH pl, n_families, n_products, families, countries, collect(p3.image)[0..3] AS images
    RETURN pl.code AS code, pl.country AS country, n_products, n_families, size(countries) AS n_countries,
           families, countries, images

Headline (both a big brand and an own label):
    MATCH (pl:Plant {kind:'approved'})<-[:MADE_AT]-(:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(r:BrandFamily {type:'retailer'})
    MATCH (pl)<-[:MADE_AT]-(:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(m:BrandFamily {type:'manufacturer', big:true})
    WITH DISTINCT pl MATCH (pl)<-[:MADE_AT]-(:Product)-[:SOLD_IN]->(c:Country)
    RETURN count(DISTINCT pl) AS plants, count(DISTINCT c) AS countries

Note: the store's BrandFamily nodes carry no `type`/`big` yet; the RETAILERS / GROUPS tables below define them.
"""
import collections
import csv
import gzip
import json
import os
import random
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PREP = os.path.join(ROOT, "data", "extract")
OUT = os.path.join(ROOT, "static", "galaxy", "galaxy.json")
N_PLANTS = int(os.environ.get("GALAXY_PLANTS", "400"))
MIN_FAM_DEG = int(os.environ.get("GALAXY_MIN_FAMILY_PLANTS", "6"))   # other brands shown as nodes if they link >= N top plants
MIN_CTRY_DEG = int(os.environ.get("GALAXY_MIN_COUNTRY_PLANTS", "10"))

csv.field_size_limit(10**8)


def slug(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


# family key -> (display name, type, aliases matched exactly, prefixes matched as key==p or key.startswith(p+'-'))
RETAILERS = {
    "aldi": ("Aldi", ["milsani", "gut-bio", "gutes-land", "golden-seafood", "meine-metzgerei", "lyttos", "moser-roth", "cucina-nobile", "trader-joe-s", "trader-joes"], ["aldi"]),
    "lidl": ("Lidl", ["milbona", "pilos", "dulano", "chef-select", "deluxe", "sondey", "solevita", "favorina", "baresa", "vitasia", "eridanous", "nixe", "pikok", "chef-select-you", "envia", "italiamo", "trattoria-alfredo", "realvalle"], ["lidl"]),
    "carrefour": ("Carrefour", ["reflets-de-france", "simpl", "groupe-carrefour", "carrefour-france", "la-nouvelle-agriculture"], ["carrefour"]),
    "auchan": ("Auchan", ["pouce", "mmm"], ["auchan"]),
    "leclerc": ("E.Leclerc", ["marque-repere", "bio-village", "e-leclerc", "eco", "nos-regions-ont-du-talent", "delisse", "tables-du-monde"], ["leclerc"]),
    "intermarche": ("Intermarché", ["paturages", "monique-ranou", "chabrior", "itineraire-des-saveurs", "claude-leger", "pecheurs-d-islande", "capitaine-cook", "top-budget", "jean-roze", "fiorini", "volae", "look"], ["intermarche"]),
    "casino": ("Casino", ["groupe-casino", "tous-les-jours", "casino-bio", "leader-price", "franprix"], ["casino"]),
    "monoprix": ("Monoprix", [], ["monoprix"]),
    "systeme-u": ("Système U", ["u", "u-bio", "u-saveurs", "les-produits-u", "produits-u", "bien-vu", "u-cuisines"], ["systeme-u"]),
    "cora": ("Cora", [], ["cora"]),
    "picard": ("Picard", [], ["picard"]),
    "tesco": ("Tesco", [], ["tesco"]),
    "sainsbury-s": ("Sainsbury's", ["sainsburys", "sainsbury"], ["sainsbury-s", "sainsburys"]),
    "asda": ("Asda", [], ["asda"]),
    "morrisons": ("Morrisons", [], ["morrisons"]),
    "waitrose": ("Waitrose", [], ["waitrose"]),
    "marks-spencer": ("Marks & Spencer", ["m-s", "marks-and-spencer"], ["marks-spencer"]),
    "edeka": ("Edeka", ["gut-gunstig"], ["edeka"]),
    "rewe": ("Rewe", ["ja", "rewe-bio", "rewe-beste-wahl"], ["rewe"]),
    "penny": ("Penny", [], ["penny"]),
    "netto": ("Netto", [], ["netto"]),
    "kaufland": ("Kaufland", ["k-classic", "k-bio"], ["kaufland"]),
    "spar": ("Spar", ["despar", "interspar", "eurospar"], ["spar"]),
    "coop": ("Coop", [], ["coop"]),
    "albert-heijn": ("Albert Heijn", ["ah"], ["albert-heijn"]),
    "jumbo": ("Jumbo", [], ["jumbo"]),
    "delhaize": ("Delhaize", [], ["delhaize"]),
    "mercadona": ("Mercadona", ["hacendado"], ["mercadona"]),
    "dia": ("Dia", [], ["dia"]),
    "eroski": ("Eroski", [], ["eroski"]),
    "continente": ("Continente", [], ["continente"]),
    "pingo-doce": ("Pingo Doce", [], ["pingo-doce"]),
    "esselunga": ("Esselunga", [], ["esselunga"]),
    "conad": ("Conad", [], ["conad"]),
    "eurospin": ("Eurospin", [], ["eurospin"]),
    "billa": ("Billa", ["clever"], ["billa"]),
    "hofer": ("Hofer", [], ["hofer"]),
    "migros": ("Migros", [], ["migros"]),
    "biocoop": ("Biocoop", [], ["biocoop"]),
}
GROUPS = {
    "nestle": ("Nestlé", ["nesquik", "maggi", "nescafe", "garden-gourmet", "purina"], ["nestle"]),
    "danone": ("Danone", ["activia", "actimel", "danette", "bledina", "alpro", "gervais", "danio", "oikos", "veloute", "evian", "volvic", "taillefine", "danonino"], ["danone"]),
    "lactalis": ("Lactalis", ["president", "lactel", "galbani", "societe", "bridel", "la-laitiere", "lepetit", "salakis", "graindorge", "rondele", "le-roitelet", "istara", "cotentin", "lou-perac", "parmalat", "siggi-s", "valmont"], ["lactalis"]),
    "savencia": ("Savencia", ["elle-vire", "caprice-des-dieux", "st-moret", "saint-agur", "saint-albray", "coeur-de-lion", "etorki", "tartare", "chavroux", "ile-de-france", "rambol"], ["savencia"]),
    "sodiaal": ("Sodiaal", ["yoplait", "candia", "entremont", "regilait"], ["sodiaal"]),
    "arla": ("Arla", ["lurpak", "castello", "apetina", "buko", "puck"], ["arla"]),
    "unilever": ("Unilever", ["knorr", "hellmann-s", "hellmanns", "ben-jerry-s", "amora", "maille"], ["unilever"]),
    "mondelez": ("Mondelez", ["milka", "lu", "oreo", "cadbury", "philadelphia", "cote-d-or", "toblerone", "belvita", "mikado", "prince"], ["mondelez"]),
    "kraft-heinz": ("Kraft Heinz", ["heinz", "kraft", "oscar-mayer"], ["kraft-heinz"]),
    "ferrero": ("Ferrero", ["kinder", "nutella", "tic-tac", "raffaello"], ["ferrero"]),
    "muller": ("Müller", ["mueller", "weihenstephan", "muller-light"], ["muller"]),
    "ldc": ("LDC", ["le-gaulois", "maitre-coq", "marie", "loue", "regalette", "traditions-d-asie"], ["ldc"]),
    "bigard": ("Bigard", ["charal", "socopa"], ["bigard"]),
    "fleury-michon": ("Fleury Michon", [], ["fleury-michon"]),
    "herta": ("Herta", [], ["herta"]),
    "labeyrie": ("Labeyrie", ["blini"], ["labeyrie"]),
    "bel": ("Bel", ["la-vache-qui-rit", "babybel", "kiri", "leerdammer", "boursin", "mini-babybel"], ["bel"]),
    "valio": ("Valio", [], ["valio"]),
    "ehrmann": ("Ehrmann", [], ["ehrmann"]),
    "friesland": ("FrieslandCampina", ["campina", "landliebe", "friesche-vlag", "chocomel"], ["friesland", "frieslandcampina"]),
}
IGNORE = {"sans-marque", "sans", "aucune", "aucune-marque", "generique", "generic", "unknown", "inconnue", "no-brand",
          "marque-distributeur", "marque-de-distributeur", "private-label", "mdd", "none", "na", "n-a", "x", "bio"}

ALIAS, PREFIX = {}, []
for table, ftype in ((RETAILERS, "retailer"), (GROUPS, "manufacturer")):
    for fk, (name, aliases, prefixes) in table.items():
        ALIAS[fk] = fk
        for a in aliases:
            ALIAS[a] = fk
        for p in prefixes:
            PREFIX.append((p, fk))
PREFIX.sort(key=lambda x: -len(x[0]))
FTYPE = {fk: "retailer" for fk in RETAILERS} | {fk: "manufacturer" for fk in GROUPS}
FNAME = {fk: v[0] for fk, v in (RETAILERS | GROUPS).items()}


def family_of(key):
    if key in ALIAS:
        return ALIAS[key]
    for p, fk in PREFIX:
        if key == p or key.startswith(p + "-"):
            return fk
    return None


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
       "hong-kong": "HK", "singapore": "SG", "thailand": "TH", "united-arab-emirates": "AE",
       "saudi-arabia": "SA", "argentina": "AR", "chile": "CL", "colombia": "CO", "belarus": "BY",
       "moldova": "MD", "georgia": "GE", "kosovo": "XK", "new-zealand": "NZ", "egypt": "EG"}
CNAME = {v: k.replace("-", " ").title() for k, v in ISO.items()}
CNAME.update({"GB": "United Kingdom", "US": "United States", "CZ": "Czechia", "BA": "Bosnia", "AE": "UAE"})
PLANT_CC = {"UK": "GB", "EL": "GR"}


def pick_extract():
    return os.path.join(PREP, "off-plants-extract-v2.tsv.gz")


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else pick_extract()
    print("extract:", src)
    plant_prod = collections.defaultdict(set)          # plant -> product codes
    prod = {}                                          # code -> (name, image, families{fk}, countries{cc})
    fam_display = collections.defaultdict(collections.Counter)  # unknown family key -> display names
    n_rows = 0
    with gzip.open(src, "rt", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            n_rows += 1
            code = (row.get("code") or "").strip()
            pks = [p.split("|") for p in (row.get("plant_keys") or "").split(",") if "|" in p]
            pks = [k for k, t in pks if t == "approved"]
            if not code or not pks:
                continue
            fams = set()
            raw_names = [b.strip() for b in (row.get("brands") or "").split(",")]
            for t in (row.get("brands_tags") or "").split(","):
                t = t.strip()
                if t.startswith("xx:"):
                    t = t[3:]
                key = slug(t)
                if not key or key in IGNORE or len(key) < 2:
                    continue
                fk = family_of(key)
                if fk is None:
                    fk = "b:" + key.replace("-", "")
                    fam_display[fk][t.strip()] += 1
                fams.add(fk)
            ccs = set()
            for t in (row.get("countries_tags") or "").split(","):
                t = t.strip()
                if t.startswith("en:") and t[3:] in ISO:
                    ccs.add(ISO[t[3:]])
            img = (row.get("image_small_url") or "").strip()
            prod[code] = ((row.get("product_name") or "").strip()[:80], img, fams, ccs,
                          ((row.get("brands") or "").split(",")[0]).strip()[:40])
            for k in pks:
                plant_prod[k].add(code)
    print(f"rows {n_rows}, products at approved plants {len(prod)}, approved plants {len(plant_prod)}")

    def fname(fk):
        if fk in FNAME:
            return FNAME[fk]
        return fam_display[fk].most_common(1)[0][0] if fam_display[fk] else fk[2:]

    # per-plant aggregates
    agg = {}
    for pl, codes in plant_prod.items():
        fw, cw = collections.Counter(), collections.Counter()
        for c in codes:
            _, _, fams, ccs, _ = prod[c]
            for f in fams:
                fw[f] += 1
            for cc in ccs:
                cw[cc] += 1
        agg[pl] = (fw, cw)

    # headline stats over all approved plants
    def is_big(f):
        return f in GROUPS
    both_big, both_any, multi_ret = [], [], []
    for pl, (fw, cw) in agg.items():
        ret = [f for f in fw if FTYPE.get(f) == "retailer"]
        big = [f for f in fw if is_big(f)]
        other = [f for f in fw if FTYPE.get(f) != "retailer"]
        if ret and big:
            both_big.append(pl)
        if ret and other:
            both_any.append(pl)
        if len(ret) >= 2:
            multi_ret.append(pl)

    def countries_of(pls):
        s = set()
        for p in pls:
            s |= set(agg[p][1])
        return s
    stats = {
        "products_scanned": n_rows,
        "products_at_approved_plants": len(prod),
        "approved_plants": len(plant_prod),
        "plants_big_and_own_label": len(both_big),
        "countries_big_and_own_label": len(countries_of(both_big)),
        "plants_brand_and_own_label": len(both_any),
        "countries_brand_and_own_label": len(countries_of(both_any)),
        "plants_2plus_retailers": len(multi_ret),
        "countries_2plus_retailers": len(countries_of(multi_ret)),
        "plant_countries": len({PLANT_CC.get(p.split("-")[0], p.split("-")[0]) for p in plant_prod}),
    }

    # top plants: most brand families, then countries, then products
    ranked = sorted(agg, key=lambda p: (-len(agg[p][0]), -len(agg[p][1]), -len(plant_prod[p]), p))
    top = ranked[:N_PLANTS]
    top_set = set(top)
    fam_deg = collections.Counter()
    for p in top:
        for f in agg[p][0]:
            fam_deg[f] += 1
    keep_fam = {f for f, d in fam_deg.items() if f in FTYPE or d >= MIN_FAM_DEG}
    ctry_deg_all = collections.Counter(c for p in top for c in agg[p][1])
    keep_ctry = {c for c, d in ctry_deg_all.items() if d >= MIN_CTRY_DEG}

    rnd = random.Random(42)
    nodes, edges = [], []
    plants_out = []
    for p in top:
        fw, cw = agg[p]
        cc = p.split("-")[0]
        cc = PLANT_CC.get(cc, cc)
        # 3 images, try to show different families
        imgs, seen_f = [], set()
        codes = sorted(plant_prod[p])
        for pass_ in (0, 1):
            for c in codes:
                name, img, fams, _, brand = prod[c]
                if not img or any(i["img"] == img for i in imgs):
                    continue
                key = tuple(sorted(fams))
                if pass_ == 0 and (not fams or key in seen_f):
                    continue
                seen_f.add(key)
                imgs.append({"img": img, "name": name, "brand": brand, "code": c})
                if len(imgs) == 3:
                    break
            if len(imgs) == 3:
                break
        fams_sorted = sorted(fw.items(), key=lambda kv: (-kv[1], kv[0]))
        nodes.append({"id": "p:" + p, "t": "plant", "label": p, "cc": cc, "n": len(plant_prod[p]),
                      "nf": len(fw), "nc": len(cw),
                      "nr": sum(1 for f in fw if FTYPE.get(f) == "retailer"),
                      "nb": sum(1 for f in fw if is_big(f)),
                      "fams": [[fname(f), FTYPE.get(f, "manufacturer"), w, f if f in keep_fam else None] for f, w in fams_sorted][:40],
                      "ctry": [[c, w] for c, w in sorted(cw.items(), key=lambda kv: (-kv[1], kv[0]))],
                      "imgs": imgs,
                      "x": rnd.uniform(-1, 1), "y": rnd.uniform(-1, 1)})
        for f, w in fw.items():
            if f in keep_fam:
                edges.append(["p:" + p, "f:" + f, w])
        for c, w in cw.items():
            if c in keep_ctry:
                edges.append(["p:" + p, "c:" + c, w])
    for f in sorted(keep_fam):
        tot = sum(agg[p][0][f] for p in top if f in agg[p][0])
        nodes.append({"id": "f:" + f, "t": "family", "label": fname(f), "ft": FTYPE.get(f, "manufacturer"),
                      "big": f in GROUPS, "known": f in FTYPE, "n": tot, "deg": fam_deg[f],
                      "x": rnd.uniform(-1, 1), "y": rnd.uniform(-1, 1)})
    ctry_deg = collections.Counter(e[1] for e in edges if e[1].startswith("c:"))
    for c, d in sorted(ctry_deg.items()):
        cc = c[2:]
        nodes.append({"id": c, "t": "country", "label": CNAME.get(cc, cc), "cc": cc, "deg": d,
                      "x": rnd.uniform(-1, 1), "y": rnd.uniform(-1, 1)})

    # subgraph stats for the banner
    sub_both = [p for p in top if any(FTYPE.get(f) == "retailer" for f in agg[p][0]) and any(is_big(f) for f in agg[p][0])]
    stats.update({
        "galaxy_plants": len(top),
        "galaxy_families": sum(1 for n in nodes if n["t"] == "family"),
        "galaxy_countries": len(ctry_deg),
        "galaxy_products": len(set().union(*(plant_prod[p] for p in top))),
        "galaxy_retailer_families": sum(1 for n in nodes if n["t"] == "family" and n["ft"] == "retailer"),
        "galaxy_big_and_own_label": len(sub_both),
    })
    data = {"stats": stats, "nodes": nodes, "edges": edges,
            "source": "Open Food Facts (ODbL), product images CC BY-SA", "extract": os.path.basename(src)}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        # no em or en dashes anywhere on the page, even inside product names
        fh.write(json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("\u2014", "-").replace("\u2013", "-"))
    print(json.dumps(stats, indent=1))
    print("nodes", len(nodes), "edges", len(edges), "size", os.path.getsize(OUT))
    print("top 15:", [(n["label"], n["nf"], n["nc"], n["n"]) for n in nodes[:15]])


if __name__ == "__main__":
    main()
