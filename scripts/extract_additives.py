"""Side file of additives for the products already in the plant extract.

Needs the FULL Open Food Facts CSV dump (about 1.6 GB gzipped, not in this repository), downloaded from
https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz and saved as
data/raw/off-products.csv.gz (data/raw/ is git-ignored). It is read once, in one pass.

Keeps, for every barcode of data/extract/off-plants-extract-v2.tsv.gz: additives_n, additives_tags,
ingredients_analysis_tags (palm oil, vegan, vegetarian) and has_ingredients (1 when Open Food Facts has an
ingredient list, so that "no additive" can be told apart from "ingredients unknown").

Usage: python scripts/extract_additives.py [full_dump.csv.gz] [plant_extract.tsv.gz] [out.tsv.gz]
Defaults: data/raw/off-products.csv.gz, data/extract/off-plants-extract-v2.tsv.gz, data/extract/off-additives.tsv.gz.
Also writes off-additives-stats.json next to the output. build.py merges the output when it is present.
"""
import collections, csv, gzip, json, os, sys

csv.field_size_limit(sys.maxsize)
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
dump = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "data", "raw", "off-products.csv.gz")
extract = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "data", "extract", "off-plants-extract-v2.tsv.gz")
out_path = sys.argv[3] if len(sys.argv) > 3 else os.path.join(HERE, "data", "extract", "off-additives.tsv.gz")
stats_path = os.path.join(os.path.dirname(out_path), "off-additives-stats.json")
if not os.path.exists(dump):
    sys.exit(f"{dump} not found: download the full Open Food Facts CSV dump first (see the docstring)")

codes = set()
with gzip.open(extract, "rt", encoding="utf-8") as f:
    for row in csv.DictReader(f, delimiter="\t"):
        codes.add(row["code"])
COLS = ["code", "additives_n", "additives_tags", "ingredients_analysis_tags"]
seen = set()
tag_count, an_count = collections.Counter(), collections.Counter()
n = kept = with_ingr = with_add = with_analysis = 0
with gzip.open(dump, "rt", encoding="utf-8", errors="replace") as f, gzip.open(out_path, "wt", encoding="utf-8") as out:
    r = csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
    w = csv.writer(out, delimiter="\t", quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
    w.writerow(COLS + ["has_ingredients"])
    for row in r:
        n += 1
        c = row.get("code")
        if c not in codes:
            continue
        kept += 1
        vals = [(row.get(k) or "").replace("\t", " ").replace("\n", " ").strip() for k in COLS]
        has_ingr = 1 if ((row.get("ingredients_text") or "").strip() or (row.get("ingredients_tags") or "").strip()) else 0
        w.writerow(vals + [has_ingr])
        if c in seen:  # the dump repeats a few codes: build.py keeps the first row, the stats count it once
            continue
        seen.add(c)
        with_ingr += has_ingr
        tags = [t for t in vals[2].split(",") if t]
        if tags:
            with_add += 1
            tag_count.update(set(tags))
        at = [t for t in vals[3].split(",") if t]
        if at:
            with_analysis += 1
            an_count.update(at)
json.dump({"rows_read": n, "kept_rows": kept, "distinct_codes_kept": len(seen), "codes_in_extract": len(codes),
           "with_ingredient_list": with_ingr, "with_at_least_one_additive": with_add,
           "with_ingredients_analysis": with_analysis, "distinct_additive_tags": len(tag_count),
           "top_additives": tag_count.most_common(60), "ingredients_analysis": an_count.most_common()},
          open(stats_path, "w"), indent=1)
print("done", n, kept, len(seen), len(codes), with_ingr, with_add, len(tag_count))
