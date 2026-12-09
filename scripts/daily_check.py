"""Daily check against the live source: which RappelConso notices came out since our data was cut, and how many
of them would land in the graph (a health mark of a plant we know, or a barcode we know).

Source: RappelConso open data API (data.economie.gouv.fr, dataset rappelconso-v2-gtin-espaces, Licence Ouverte 2.0).
Cut-off: the latest publication date in data/extract/rappelconso.json.gz (the notices the store was built from).
Known plants and barcodes: data/extract/off-plants-extract-v2.tsv.gz (the Open Food Facts side of the build).
Health marks are read with the same parser as build.py (normalize_plant_code).

Usage: python scripts/daily_check.py [--since YYYY-MM-DDTHH:MM:SS] [--json out.json]
Writes a Markdown summary to stdout and, in GitHub Actions, to the job summary.
Exit code 0 even when the source is down (the summary says so): an outage upstream is not a bug here.
"""
import argparse, csv, datetime, gzip, json, os, sys, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from build import normalize_plant_code  # noqa: E402  (same parser as the build)

API = "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/rappelconso-v2-gtin-espaces/records"
FIELDS = ("id,numero_fiche,numero_version,date_publication,categorie_produit,marque_salubrite,identification_produits,"
          "libelle,marque_produit,motif_rappel,lien_vers_la_fiche_rappel")
csv.field_size_limit(sys.maxsize)


def cutoff():
    recs = json.load(gzip.open(os.path.join(ROOT, "data", "extract", "rappelconso.json.gz"), "rt", encoding="utf-8"))
    return max(r.get("date_publication") or "" for r in recs)[:19]


def known():
    plants, codes = set(), set()
    with gzip.open(os.path.join(ROOT, "data", "extract", "off-plants-extract-v2.tsv.gz"), "rt", encoding="utf-8",
                   errors="replace") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            keys = [i.split("|", 1)[0] for i in (row.get("plant_keys") or "").split(",") if "|" in i]
            if keys:
                plants.update(keys)
                codes.add((row.get("code") or "").strip().lstrip("0"))
    names = {}
    for fn in ("plants_eu.json", "plants_fr.json"):
        p = os.path.join(ROOT, "data", fn)
        if os.path.exists(p):
            names.update(json.load(open(p, encoding="utf-8")).get("plants", {}))
    return plants, codes - {""}, names


def fetch(since):
    rows, offset = [], 0
    while True:
        q = urllib.parse.urlencode({"where": f"date_publication > date'{since}'", "select": FIELDS,
                                    "order_by": "date_publication", "limit": 100, "offset": offset})
        req = urllib.request.Request(API + "?" + q, headers={"User-Agent": "whopakit-daily-check (open data)"})
        with urllib.request.urlopen(req, timeout=30) as r:
            page = json.load(r)
        rows += page.get("results") or []
        offset += 100
        if offset >= (page.get("total_count") or 0) or offset >= 9900:
            return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default=None)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    since = a.since or cutoff()
    plants, codes, names = known()
    report = {"checked_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
              "since": since, "source": API, "known_plants": len(plants), "known_barcodes": len(codes)}
    try:
        rows = fetch(since)
    except Exception as e:  # source down, timeout, schema change: report it, do not fail the build
        report.update(status="source unreachable", error=f"{e.__class__.__name__}: {e}"[:300])
        rows = None
    lines = [f"## RappelConso since {since} (UTC)", ""]
    if rows is None:
        lines.append(f"Source unreachable today: {report['error']}. Nothing to compare; this is not a failure.")
    else:
        latest = {}
        for r in rows:  # one line per notice: keep its latest version
            k = r.get("numero_fiche") or r.get("id")
            if k not in latest or (r.get("numero_version") or 0) > (latest[k].get("numero_version") or 0):
                latest[k] = r
        food = [r for r in latest.values() if (r.get("categorie_produit") or "").lower().startswith("alimentation")]
        marked, hits = [], []
        for r in latest.values():
            keys = [k for k, _, _ in normalize_plant_code(r.get("marque_salubrite") or "")]
            gt = set()
            for ident in r.get("identification_produits") or []:
                for part in str(ident).split("$"):
                    g = "".join(ch for ch in part if ch.isdigit()).lstrip("0")
                    if len(g) >= 7 and g in codes:
                        gt.add(g)
            if keys:
                marked.append(r)
            in_plants = [k for k in keys if k in plants]
            if in_plants or gt:
                hits.append({"id": str(r.get("id")), "date": (r.get("date_publication") or "")[:10],
                             "health_mark": r.get("marque_salubrite"), "plants": in_plants,
                             "plant_names": [(names.get(k) or {}).get("name") or (names.get(k) or {}).get("town") for k in in_plants],
                             "barcodes_known": sorted(gt), "title": (r.get("libelle") or "")[:80],
                             "url": r.get("lien_vers_la_fiche_rappel")})
        report.update(status="ok", new_notices=len(latest), new_food_notices=len(food), with_health_mark=len(marked),
                      known_plant_or_barcode=len(hits), hits=hits)
        lines += [f"- New notices: **{len(latest)}** ({len(food)} food)",
                  f"- With a health mark: **{len(marked)}**",
                  f"- Health mark of a plant in our graph, or a barcode in our graph: **{len(hits)}** "
                  f"(out of {len(plants):,} plants and {len(codes):,} barcodes)", ""]
        if hits:
            lines += ["| Notice | Date | Health mark | Plant in the graph | Known barcode |", "|---|---|---|---|---|"]
            for h in hits:
                pl = ", ".join(f"{k} ({n})" if n else k for k, n in zip(h["plants"], h["plant_names"])) or "-"
                lines.append(f"| [{h['id']}]({h['url']}) | {h['date']} | {h['health_mark'] or '-'} | {pl} | "
                             f"{', '.join(h['barcodes_known']) or '-'} |")
        lines += ["", "These notices are not in the committed store yet: a rebuild (python build.py) would link them."]
    text = "\n".join(lines)
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text + "\n")
    if a.json:
        json.dump(report, open(a.json, "w", encoding="utf-8"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
