"""Side file of scores and allergens for the products already in the plant extract.

Needs the FULL Open Food Facts CSV dump (about 1.6 GB gzipped, not in this repository), downloaded from
https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz and saved as
data/raw/off-products.csv.gz (data/raw/ is git-ignored). It is read once, in one pass.

Keeps, for every barcode of data/extract/off-plants-extract-v2.tsv.gz: Nutri-Score (grade and score), NOVA group,
Green-Score (environmental score grade and value), allergens, traces and the number of additives.

Usage: python scripts/extract_scores.py [full_dump.csv.gz] [plant_extract.tsv.gz] [out.tsv.gz]
Defaults: data/raw/off-products.csv.gz, data/extract/off-plants-extract-v2.tsv.gz, data/extract/off-scores.tsv.gz.
Also writes off-scores-stats.json next to the output. build.py merges the output when it is present.
"""
import collections, csv, gzip, json, os, sys

csv.field_size_limit(sys.maxsize)
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
dump = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "data", "raw", "off-products.csv.gz")
extract = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "data", "extract", "off-plants-extract-v2.tsv.gz")
out_path = sys.argv[3] if len(sys.argv) > 3 else os.path.join(HERE, "data", "extract", "off-scores.tsv.gz")
stats_path = os.path.join(os.path.dirname(out_path), "off-scores-stats.json")
if not os.path.exists(dump):
    sys.exit(f"{dump} not found: download the full Open Food Facts CSV dump first (see the docstring)")

codes = set()
with gzip.open(extract, "rt", encoding="utf-8") as f:
    for row in csv.DictReader(f, delimiter="\t"):
        codes.add(row["code"])
COLS = ["code", "nutriscore_grade", "nutriscore_score", "nova_group", "environmental_score_grade",
        "environmental_score_score", "allergens", "traces_tags", "additives_n", "allergens_en"]
st = {c: collections.Counter() for c in ("nutriscore_grade", "nova_group", "environmental_score_grade")}
n = kept = 0
with gzip.open(dump, "rt", encoding="utf-8", errors="replace") as f, gzip.open(out_path, "wt", encoding="utf-8") as out:
    r = csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
    w = csv.writer(out, delimiter="\t", quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
    w.writerow(COLS)
    for row in r:
        n += 1
        if row.get("code") not in codes:
            continue
        kept += 1
        w.writerow([(row.get(k) or "").replace("\t", " ").replace("\n", " ").strip() for k in COLS])
        for k in st:
            st[k][(row.get(k) or "").strip()] += 1
json.dump({"rows_read": n, "kept": kept, "codes_in_extract": len(codes), **{k: v.most_common() for k, v in st.items()}},
          open(stats_path, "w"), indent=1)
print("done", n, kept, len(codes))
