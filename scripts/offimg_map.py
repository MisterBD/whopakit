"""code -> image id of the front photo the site shows, for the Open Food Facts mirror on AWS
(openfoodfacts-images/data/<path>/<imgid>.400.jpg). Source: the Open Food Facts parquet export on Hugging Face
(ODbL), only the code and images columns are read (HTTP range requests). Output: shards static/data/offimg/<3 digits>.json"""
import csv, gzip, json, os, re, sys, time, collections
import duckdb
# Usage: python scripts/offimg_map.py data/extract/off-plants-extract-v2.tsv.gz food.parquet static/data/offimg
# food.parquet: https://huggingface.co/datasets/openfoodfacts/product-database/resolve/main/food.parquet (7.8 GB, ODbL)
EXTRACT, U, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
csv.field_size_limit(10**9)
want = {}
with gzip.open(EXTRACT, "rt", encoding="utf-8") as f:
    for r in csv.DictReader(f, delimiter="\t"):
        m = re.search(r"/images/products/[0-9/]+/([a-z]+(?:_[a-z]{2})?)\.\d+\.\d+\.jpg", r.get("image_small_url") or "")
        if m:
            want[r["code"]] = m.group(1)
print(len(want), "products with a photo", flush=True)
con = duckdb.connect()
con.execute("SET threads=2; SET memory_limit='3GB'; SET preserve_insertion_order=false;")
con.execute("CREATE TABLE w(code VARCHAR, k VARCHAR)")
con.executemany("INSERT INTO w VALUES (?, ?)", list(want.items()))
t = time.time()
rows = con.execute(f"""
  SELECT p.code, w.k, list_filter(p.images, lambda x: x.key LIKE 'front%') AS im
  FROM read_parquet('{U}') p JOIN w ON p.code = w.code""").fetchall()
print(len(rows), "rows in", round(time.time() - t), "s", flush=True)
shards = collections.defaultdict(dict)
hit = 0
for code, k, im in rows:
    imgid = None
    for x in im or []:
        if x["key"] == k and x["imgid"]:
            imgid = x["imgid"]; break
    if imgid is None:
        for x in im or []:
            if x["key"].startswith("front") and x["imgid"]:
                imgid = x["imgid"]; break
    if imgid:
        shards[code[:3]][code] = imgid; hit += 1
os.makedirs(OUT, exist_ok=True)
for s, d in shards.items():
    with open(os.path.join(OUT, s + ".json"), "w") as f:
        json.dump(d, f, separators=(",", ":"))
print(hit, "codes mapped in", len(shards), "shards", flush=True)
