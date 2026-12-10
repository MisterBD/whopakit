"""Export the Whopakit graph (whole, or a slice) for the in-browser playground (static/play/).

Usage: python scripts/make_wasm_graph.py [--scope full|recall|top500|quick] [--store PATH] [--out PATH]
Defaults: --scope full, --store store/sameplant.rl, --out static/play/data/whopakit-<scope>.json.gz
Work on a COPY of the store when the app server has it open (the Python driver takes an exclusive lock).
Then: node scripts/make_wasm_image.mjs <out> static/play/data/<scope>/ turns the export into the store image the
page copies into the browser's private file system (OPFS) and opens with the engine.

Why an export and not the .rl file: @relate/relate-wasm 1.6.0 runs an in-memory store or an OPFS store; it cannot
open the bytes of a .rl file (fixed upstream on main, not released yet).

Scopes:
- full:   every node and every relationship of the store;
- recall: every plant named by a recall, with everything around it (products, brands, countries, recalls);
- top500: the 500 approved plants with the most brand families, plus the plants of the 40 home recalls;
- quick:  the 45-plant story of the first playground (40 home recalls, 40 top plants, FR-25-155-001).
A slice keeps the products made at its plants, their brands, brand families and countries, the recalls that name
one of its plants or recall (or likely show) one of its products, the countries that issued those recalls, and a
relationship only when both ends are in the slice. The additive reference (Additive, Source, EVIDENCE) is always whole.

Relationships (store v9, recalls from across Europe): MADE_AT, HAS_BRAND, IN_FAMILY, SOLD_IN, RECALLS, AT_PLANT,
CONTAINS, EVIDENCE, plus ISSUED_IN (Recall -> Country that published it), NAMES_BRAND (Recall -> BrandFamily named
in the notice, with how and score) and LIKELY_PRODUCT (Recall -> Product matched from the notice photo, with score).
Store v10 adds, when the store has them: Company with OWNED_BY (BrandFamily -> Company), OPERATED_BY (Plant -> Company),
PART_OF (Company -> Company), each with source, confidence and kind; Ingredient with HAS_INGREDIENT (Product, rank),
IS_A (taxonomy, source), IS_ADDITIVE (-> Additive); Alert (ingredient alerts, never a product recall) with
CONCERNS_INGREDIENT (Recall or Alert -> Ingredient, how, confidence, agent) and ISSUED_IN (Alert -> Country).
A relationship type may have two start labels (CONCERNS_INGREDIENT, ISSUED_IN): one group per pair of labels, and the
counts add up per type. A slice keeps every Company and Ingredient, and the alerts naming an ingredient of the slice.

What is left out, to keep the store the browser opens small (opening time grows with its size):
- image URLs (Product.image, Recall.image);
- Product.additive_codes (the same facts as the CONTAINS relationships), has_allergen_info, has_ingredients and the
  score details our_score_parts, our_score_nutrition, our_score_additives, our_score_processing
  (our_score and our_score_band stay);
- empty strings and empty lists: the property is not set (so `p.vegan = 'yes'` works as on the server,
  `p.vegan = ''` does not).

Format "whopakit-wasm/2" (JSON, gzip):
- nodes: [{label, key, props, rows}], rows are arrays in the order of props, the key first;
- rels:  [{type, from: [label, key], to: [label, key], a, b, props?, p?}]
  a and b are positions in the rows of the from and to node groups (the file never repeats a barcode);
  the pairs are sorted and a is delta-encoded (a[i] is the gap from the previous pair), which gzip likes;
  p holds the relationship properties, in the order of props.
Em and en dashes in texts are replaced with a hyphen, as the app does when it serves them.
Product names: a few Open Food Facts entries are test scans named after a third-party app. The same rule as _clean()
and _TEST_SCAN in app.py: the test prefix goes, the rest of the name stays, a name left empty is '' (kept as '',
as the API serves it). Nothing else changes.
"""
import argparse, datetime, gzip, json, os, re, sys, time

os.environ.setdefault("RELATE_TELEMETRY", "0")
import relate

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ap = argparse.ArgumentParser()
ap.add_argument("--scope", default="full", choices=["full", "recall", "top500", "quick"])
ap.add_argument("--store", default=os.path.join(HERE, "store", "sameplant.rl"))
ap.add_argument("--out", default=None)
args = ap.parse_args()
out = args.out or os.path.join(HERE, "static", "play", "data", f"whopakit-{args.scope}.json.gz")
DEMO_PLANT = "FR-25-155-001"
DROP = {"Product": {"image", "additive_codes", "has_allergen_info", "has_ingredients", "our_score_parts",
                    "our_score_nutrition", "our_score_additives", "our_score_processing"},
        "Recall": {"image"}, "Alert": {"image"}}
KEYS = {"Plant": "code", "Product": "code", "Recall": "id", "Brand": "key", "BrandFamily": "key",
        "Country": "code", "Additive": "code", "Source": "id", "Company": "id", "Ingredient": "id", "Alert": "id"}
ORDER = ["Country", "Source", "Additive", "Ingredient", "Company", "Plant", "BrandFamily", "Brand", "Recall", "Alert",
         "Product"]
# (type, start label, end label): a type may come from two labels
REL_ENDS = [("MADE_AT", "Product", "Plant"), ("HAS_BRAND", "Product", "Brand"), ("IN_FAMILY", "Brand", "BrandFamily"),
            ("SOLD_IN", "Product", "Country"), ("RECALLS", "Recall", "Product"), ("AT_PLANT", "Recall", "Plant"),
            ("CONTAINS", "Product", "Additive"), ("EVIDENCE", "Additive", "Source"),
            ("ISSUED_IN", "Recall", "Country"), ("NAMES_BRAND", "Recall", "BrandFamily"),
            ("LIKELY_PRODUCT", "Recall", "Product"),
            ("OWNED_BY", "BrandFamily", "Company"), ("OPERATED_BY", "Plant", "Company"), ("PART_OF", "Company", "Company"),
            ("HAS_INGREDIENT", "Product", "Ingredient"), ("IS_A", "Ingredient", "Ingredient"),
            ("IS_ADDITIVE", "Ingredient", "Additive"), ("CONCERNS_INGREDIENT", "Recall", "Ingredient"),
            ("CONCERNS_INGREDIENT", "Alert", "Ingredient"), ("ISSUED_IN", "Alert", "Country")]
REL_PROPS = {"EVIDENCE", "NAMES_BRAND", "LIKELY_PRODUCT", "OWNED_BY", "OPERATED_BY", "PART_OF", "HAS_INGREDIENT", "IS_A",
             "CONCERNS_INGREDIENT"}   # the relationship types that carry properties

t0 = time.time()
S = relate.connect(args.store, read_only=True)


def clean(v):
    if isinstance(v, (datetime.date, datetime.datetime)):
        return v.isoformat()
    if isinstance(v, str):
        return v.replace("\u2014", "-").replace("\u2013", "-")
    if isinstance(v, (list, tuple)):
        return [clean(x) for x in v]
    if isinstance(v, dict):
        return {k: clean(x) for k, x in v.items()}
    return v


_TEST_SCAN = re.compile(r"(?i)\b(?:test[\s_-]*yuka|yuka[\s_-]*tes?t?|yuka)\b[\s_:-]*")   # as in app.py


def clean_name(v):
    """A product name, as app.py's _clean() serves it (after the dash rule of clean())."""
    if isinstance(v, str) and "yuka" in v.lower():
        v = _TEST_SCAN.sub(" ", v).strip(" -:_")
    return v


def rows(q, p=None):
    return [{k: clean(r[k]) for k in r.keys()} for r in S.execute(q, p or {})]


def col(q):
    return rows(q)[0]["c"]


def keep(v):
    return v is not None and v != "" and v != []


# ---------------------------------------------------------------- read everything once
data, n_test_names = {}, 0
for label in ORDER:
    data[label] = {}
    for r in rows(f"MATCH (n:{label}) RETURN properties(n) AS n"):
        d = {k: v for k, v in r["n"].items() if k not in DROP.get(label, ()) and keep(v)}
        if label == "Product" and "name" in d and clean_name(d["name"]) != d["name"]:
            d["name"], n_test_names = clean_name(d["name"]), n_test_names + 1
        data[label][d[KEYS[label]]] = d
edges = {}
for typ, fl, tl in REL_ENDS:
    q = f"MATCH (a:{fl})-[x:{typ}]->(b:{tl}) RETURN a.{KEYS[fl]} AS a, b.{KEYS[tl]} AS b"
    if typ in REL_PROPS:
        q += ", properties(x) AS p"
    edges[(typ, fl)] = [(r["a"], r["b"], {k: v for k, v in (r.get("p") or {}).items() if keep(v)} or None) for r in rows(q)]
print(f"  read {sum(map(len, data.values()))} nodes, {sum(map(len, edges.values()))} relationships, "
      f"{time.time() - t0:.0f} s, {n_test_names} test-scan product names cleaned", file=sys.stderr)

# ---------------------------------------------------------------- selection (sets of keys per label)
selection = {"scope": args.scope}
if args.scope == "full":
    sel = {label: set(data[label]) for label in ORDER}
else:
    home_recall_plants = col("""
MATCH (r:Recall)-[:AT_PLANT]->(:Plant) WHERE r.n_siblings > 0
WITH DISTINCT r ORDER BY r.n_siblings DESC, r.n_sibling_countries DESC LIMIT 40
MATCH (r)-[:AT_PLANT]->(pl:Plant) RETURN collect(DISTINCT pl.code) AS c""")
    if args.scope == "recall":
        plants = col("MATCH (pl:Plant)<-[:AT_PLANT]-(:Recall) RETURN collect(DISTINCT pl.code) AS c")
    else:
        n_top = 500 if args.scope == "top500" else 40
        plants = col(f"""
MATCH (pl:Plant {{kind: 'approved'}})
WITH pl ORDER BY pl.n_families DESC, pl.n_countries DESC LIMIT {n_top}
RETURN collect(pl.code) AS c""")
    pc = set(plants) | set(home_recall_plants) | {DEMO_PLANT}
    E = lambda t, f: edges.get((t, f), [])
    codes = {a for a, b, _ in E("MADE_AT", "Product") if b in pc}
    rids = ({a for a, b, _ in E("AT_PLANT", "Recall") if b in pc} | {a for a, b, _ in E("RECALLS", "Recall") if b in codes}
            | {a for a, b, _ in E("LIKELY_PRODUCT", "Recall") if b in codes})
    bk = {b for a, b, _ in E("HAS_BRAND", "Product") if a in codes}
    fk = {b for a, b, _ in E("IN_FAMILY", "Brand") if a in bk}
    ings = {b for a, b, _ in E("HAS_INGREDIENT", "Product") if a in codes}
    aids = {a for a, b, _ in E("CONCERNS_INGREDIENT", "Alert") if b in ings}
    cc = ({b for a, b, _ in E("SOLD_IN", "Product") if a in codes} | {b for a, b, _ in E("ISSUED_IN", "Recall") if a in rids}
          | {b for a, b, _ in E("ISSUED_IN", "Alert") if a in aids})
    sel = {"Plant": pc, "Product": codes, "Recall": rids, "Brand": bk, "BrandFamily": fk, "Country": cc,
           "Additive": set(data["Additive"]), "Source": set(data["Source"]), "Company": set(data["Company"]),
           "Ingredient": set(data["Ingredient"]), "Alert": aids}
    selection["plants"] = len(pc)
    selection["home_recall_plants"] = sorted(home_recall_plants)

# ---------------------------------------------------------------- nodes
groups, index = {}, {}
for label in ORDER:
    key = KEYS[label]
    rows_ = sorted((data[label][k] for k in sel[label]), key=lambda d: str(d[key]))
    props = [key] + sorted({k for d in rows_ for k in d} - {key})
    groups[label] = {"label": label, "key": key, "props": props, "rows": [[d.get(k) for k in props] for d in rows_]}
    index[label] = {d[key]: i for i, d in enumerate(rows_)}

# ---------------------------------------------------------------- relationships
rels = []
for typ, fl, tl in REL_ENDS:
    fi, ti = index[fl], index[tl]
    pairs = sorted(((fi[a], ti[b], p) for a, b, p in edges[(typ, fl)] if a in fi and b in ti), key=lambda x: (x[0], x[1]))
    if not pairs and not edges[(typ, fl)]:
        continue   # a v9 store: no v10 relationship of this kind
    a, prev = [], 0
    for i, _, _ in pairs:
        a.append(i - prev)
        prev = i
    g = {"type": typ, "from": [fl, KEYS[fl]], "to": [tl, KEYS[tl]], "a": a, "b": [j for _, j, _ in pairs]}
    if typ in REL_PROPS:
        names = sorted({k for _, _, p in pairs for k, v in (p or {}).items() if v is not None})
        g["props"] = names
        g["p"] = [[(p or {}).get(k) for k in names] for _, _, p in pairs]
    rels.append(g)

nodes = [groups[l] for l in ORDER if groups[l]["rows"]]
doc = {
    "format": "whopakit-wasm/2",
    "built": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
    "source": os.path.basename(args.store),
    "scope": args.scope,
    "full_store_nodes": sum(map(len, data.values())),
    "full_store_rels": sum(map(len, edges.values())),
    "full_store_mb": round(os.path.getsize(args.store) / 1e6),
    "selection": selection,
    "left_out": "image URLs; Product.additive_codes, has_allergen_info, has_ingredients, our_score_parts, "
                "our_score_nutrition, our_score_additives, our_score_processing; empty strings and empty lists",
    "credits": ["Open Food Facts (ODbL): products, plant codes, scores, allergens, additives",
                "RappelConso (Licence Ouverte 2.0) and the official notices of other European food safety "
                "authorities, each under its own terms: recall notices",
                "National lists of approved establishments: plant names and operators (French Ministry of Agriculture, DGAL; other EU lists)",
                "Corporate links: Wikidata (CC0), recherche-entreprises.api.gouv.fr (legal entities only), Open Food Facts owner field",
                "Ingredient taxonomy: Open Food Facts (ODbL); ingredient alerts: RASFF Window and national authorities"],
    "counts": {"nodes": {g["label"]: len(g["rows"]) for g in nodes if g["rows"]},
               "rels": {t: sum(len(g["b"]) for g in rels if g["type"] == t) for t in dict.fromkeys(g["type"] for g in rels)}},
    "nodes": nodes,
    "rels": rels,
}
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
raw = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
for ch in ("\u2014", "\u2013"):
    assert ch.encode("utf-8") not in raw, "dash left in the export"
tmp = out + ".tmp"
with open(tmp, "wb") as f:
    f.write(gzip.compress(raw, compresslevel=9, mtime=0))
os.replace(tmp, out)
n_nodes = sum(doc["counts"]["nodes"].values())
n_rels = sum(doc["counts"]["rels"].values())
print(f"{out}: {n_nodes} nodes, {n_rels} relationships, json {len(raw) / 1e6:.2f} MB, "
      f"gzip {os.path.getsize(out) / 1e6:.2f} MB, {time.time() - t0:.1f} s")
print(json.dumps(doc["counts"]))
