"""Compact side file with the lot details of each RappelConso notice that is in the graph.

Usage: python scripts/recall_details.py <rappelconso.json[.gz]> <store.rl> [out=data/recall_details.json]
identification_produits entries look like "GTIN$lots$date type$date$": kept as-is, split, never interpreted.
"""
import gzip, json, os, sys
os.environ.setdefault("RELATE_TELEMETRY", "0")
import relate

src, store = sys.argv[1], sys.argv[2]
out = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "recall_details.json")
rows = json.load(gzip.open(src) if src.endswith(".gz") else open(src))
db = relate.connect(store, read_only=True)
ids = {r["id"] for r in db.execute("MATCH (r:Recall) RETURN r.id AS id")}
res = {}
for x in rows:
    rid = str(x.get("id"))
    if rid not in ids:
        continue
    ident = x.get("identification_produits") or []
    if isinstance(ident, str):
        ident = [ident]
    lots = []
    for e in ident[:60]:
        p = (str(e).split("$") + ["", "", "", ""])[:4]
        lots.append({"gtin": p[0].strip(), "lot": p[1].strip()[:120], "date_type": p[2].strip()[:40], "date": p[3].strip()[:10]})
    res[rid] = {"fiche": x.get("numero_fiche") or "", "health_mark": x.get("marque_salubrite") or "",
                "sale_from": (x.get("date_debut_commercialisation") or "")[:10],
                "sale_to": (x.get("date_date_fin_commercialisation") or "")[:10],
                "area": (x.get("zone_geographique_de_vente") or "")[:160], "lots": lots}
os.makedirs(os.path.dirname(out), exist_ok=True)
json.dump(res, open(out, "w"), ensure_ascii=False, separators=(",", ":"))
print(f"{out}: {len(res)} notices, {sum(len(v['lots']) for v in res.values())} lot lines, {os.path.getsize(out)//1024} KB")
