#!/usr/bin/env python3
"""Build the Europe version of static/map/ (map.json, europe.geojson, departements.geojson).

Inputs (ROOT = the work folder of this lot):
  data/store/{plants,fams,recalls}.json   export_store.py, from a read-only copy of the Relate store
  data/plants_fr.json, data/plants_eu.json official lists of approved establishments (name, town, postcode)
  data/fr/*                               the French inputs of the first map (geo.api.gouv.fr communes, departements,
                                          france-geojson outlines, Alim'confiance export), copied from its folder
  dl/geonames/cities500.txt               GeoNames, places with 500+ inhabitants (CC BY 4.0)
  dl/geonames/postal/allCountries.txt     GeoNames postal codes (CC BY 4.0)
  dl/ne_50m_admin_0_countries.geojson     Natural Earth 1:50m countries (public domain)

France keeps the rules of the first map (commune of the health mark, registered address from Alim'confiance when it
agrees with the commune), plus a new step for the plants it left at the centre of their département: the town or the
postcode of the official list. Other countries: the town of the official list (GeoNames, same country), else its
postcode, else the region printed in the code (Spanish province, German Land), else the centre of the country, marked
approximate. Plant codes that are not health marks of a European country are not drawn (counted as unplaced).

Run: python3 -I build_map.py ROOT OUT_DIR
"""
import collections, csv, datetime, json, math, re, statistics, sys, unicodedata
from pathlib import Path

ROOT, OUT = Path(sys.argv[1]), Path(sys.argv[2])
D, DL = ROOT / "data", ROOT / "dl"
OUT.mkdir(parents=True, exist_ok=True)
csv.field_size_limit(10 ** 8)

# ------------------------------------------------------------------ countries
# health-mark country code -> ISO code, English name, centre (lat, lon) of the mainland
COUNTRIES = {
    "FR": ("FR", "France", 46.6, 2.4), "ES": ("ES", "Spain", 40.2, -3.6), "IT": ("IT", "Italy", 42.8, 12.6),
    "DE": ("DE", "Germany", 51.1, 10.4), "UK": ("GB", "United Kingdom", 53.4, -1.9), "PL": ("PL", "Poland", 52.1, 19.4),
    "BE": ("BE", "Belgium", 50.6, 4.6), "NL": ("NL", "Netherlands", 52.2, 5.6), "PT": ("PT", "Portugal", 39.6, -8.0),
    "RO": ("RO", "Romania", 45.9, 24.9), "RS": ("RS", "Serbia", 44.0, 20.9), "AT": ("AT", "Austria", 47.6, 14.1),
    "SE": ("SE", "Sweden", 62.0, 15.5), "GR": ("GR", "Greece", 39.3, 22.0), "EL": ("GR", "Greece", 39.3, 22.0),
    "IE": ("IE", "Ireland", 53.2, -7.7), "HU": ("HU", "Hungary", 47.2, 19.4), "CZ": ("CZ", "Czechia", 49.8, 15.5),
    "FI": ("FI", "Finland", 62.5, 26.0), "DK": ("DK", "Denmark", 56.0, 9.3), "BG": ("BG", "Bulgaria", 42.7, 25.3),
    "HR": ("HR", "Croatia", 45.4, 16.2), "LT": ("LT", "Lithuania", 55.3, 23.9), "LV": ("LV", "Latvia", 56.9, 24.6),
    "EE": ("EE", "Estonia", 58.6, 25.0), "SI": ("SI", "Slovenia", 46.1, 14.8), "SK": ("SK", "Slovakia", 48.7, 19.5),
    "CY": ("CY", "Cyprus", 35.0, 33.2), "LU": ("LU", "Luxembourg", 49.8, 6.1),
}
# region printed in the code: Spanish province (plate letters) and German Land -> its capital, found in GeoNames
ES_PROV = {"A": "Alicante", "AB": "Albacete", "AL": "Almeria", "AV": "Avila", "B": "Barcelona", "BA": "Badajoz",
           "BI": "Bilbao", "BU": "Burgos", "C": "A Coruna", "CA": "Cadiz", "CC": "Caceres", "CE": "Ceuta",
           "CO": "Cordoba", "CR": "Ciudad Real", "CS": "Castello de la Plana", "CU": "Cuenca",
           "GC": "Las Palmas de Gran Canaria", "GI": "Girona", "GR": "Granada", "GU": "Guadalajara", "H": "Huelva",
           "HU": "Huesca", "J": "Jaen", "L": "Lleida", "LE": "Leon", "LO": "Logrono", "LU": "Lugo", "M": "Madrid",
           "MA": "Malaga", "ML": "Melilla", "MU": "Murcia", "NA": "Pamplona", "O": "Oviedo", "OR": "Ourense",
           "P": "Palencia", "PM": "Palma", "IB": "Palma", "PO": "Pontevedra", "S": "Santander", "SA": "Salamanca",
           "SE": "Sevilla", "SG": "Segovia", "SO": "Soria", "SS": "Donostia", "T": "Tarragona", "TE": "Teruel",
           "TF": "Santa Cruz de Tenerife", "TO": "Toledo", "V": "Valencia", "VA": "Valladolid", "VI": "Vitoria-Gasteiz",
           "Z": "Zaragoza", "ZA": "Zamora"}
DE_LAND = {"BW": "Stuttgart", "BY": "Munich", "BE": "Berlin", "BB": "Potsdam", "HB": "Bremen", "HH": "Hamburg",
           "HE": "Wiesbaden", "MV": "Schwerin", "NI": "Hannover", "NW": "Dusseldorf", "RP": "Mainz",
           "SL": "Saarbrucken", "SN": "Dresden", "ST": "Magdeburg", "SH": "Kiel", "TH": "Erfurt"}


def strip_acc(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c))


def norm(s):
    s = strip_acc(s).lower().replace("ß", "ss").replace("ł", "l").replace("ø", "o").replace("æ", "ae").replace("đ", "d")
    s = re.sub(r"\(.*?\)", " ", s)
    return re.sub(r"[^a-z]+", " ", s).strip()


def town_keys(t):
    """Name variants of a town of an official list, most specific first."""
    out = []
    for part in [t] + re.split(r"[,/;]| - ", t or ""):
        n = norm(part)
        w = n.split()
        if len(w) == 2 and w[0] == w[1]:   # "Volos Volos"
            n = w[0]
        n = re.sub(r" (linn|alevik|alev|vald|kula|k)$", "", n)
        if not n:
            continue
        for v in (n, re.sub(r"^(gemeinde|stadt|markt|comune di|municipality of|city of|town of|gmina|miasto) ", "", n),
                  re.sub(r" (am|an der|im|in|bei|ob der|sul|sulla|di|de|del) .*$", "", n), re.sub(r" \w$", "", n)):
            if v and v not in out:
                out.append(v)
    return out


def hav_km(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


# ------------------------------------------------------------------ GeoNames
ISO = {v[0] for v in COUNTRIES.values()}
cities = collections.defaultdict(lambda: collections.defaultdict(list))   # iso -> name -> [(pop, lat, lon)]
cities_alt = collections.defaultdict(lambda: collections.defaultdict(list))
with open(DL / "geonames" / "cities500.txt", encoding="utf-8") as fh:
    for line in fh:
        f = line.rstrip("\n").split("\t")
        if len(f) < 15 or (f[8] not in ISO and f[8] != "AX"):
            continue
        if f[8] == "AX":
            f[8] = "FI"
        pt = (int(f[14] or 0), float(f[4]), float(f[5]))
        for n in {norm(f[1]), norm(f[2])} - {""}:
            cities[f[8]][n].append(pt)
        for a in f[3].split(",")[:40]:
            n = norm(a)
            if len(n) >= 3:
                cities_alt[f[8]][n].append(pt)
postal = collections.defaultdict(lambda: collections.defaultdict(list))   # iso -> postcode -> [(lat, lon)]
with open(DL / "geonames" / "postal" / "allCountries.txt", encoding="utf-8") as fh:
    for line in fh:
        f = line.rstrip("\n").split("\t")
        if len(f) < 11 or f[0] not in ISO or not f[9] or not f[10]:
            continue
        pc = re.sub(r"\s+", "", f[1].upper())
        postal[f[0]][pc].append((float(f[9]), float(f[10])))
postal_pt = {c: {k: (statistics.fmean(p[0] for p in v), statistics.fmean(p[1] for p in v)) for k, v in m.items()}
             for c, m in postal.items()}


def postcode_pt(iso, pc):
    if not pc:
        return None
    m = postal_pt.get(iso, {})
    s = re.sub(r"^[A-Z]{1,2}-(?=\d)", "", re.sub(r"\s+", "", str(pc).upper()))
    for k in (s, "L-" + s if iso == "LU" else None, s.split("-")[0] if iso == "PT" else None, re.sub(r"[^0-9]", "", s)[:4] if iso == "NL" else None,
              re.sub(r"\d[A-Z]{2}$", "", s) if iso == "GB" else None, s[:3] if iso == "IE" else None):
        if k and k in m:
            return m[k]
    return None


def city_pt(iso, town, near=None):
    """Point of a town in GeoNames: exact name first, then alternate names; among homonyms, the one nearest to the
    postcode when known (and within 40 km), else the most populated."""
    for table in (cities[iso], cities_alt[iso]):
        for k in town_keys(town):
            cand = table.get(k)
            if not cand:
                continue
            if near:
                best = min(cand, key=lambda p: hav_km(near, (p[1], p[2])))
                if hav_km(near, (best[1], best[2])) <= 40:
                    return (best[1], best[2])
                continue
            best = max(cand, key=lambda p: p[0])
            return (best[1], best[2])
    return None


def capital_pt(iso, name):
    return city_pt(iso, name)


# ------------------------------------------------------------------ France (rules of the first map)
communes = json.load(open(D / "fr" / "communes.json")) + json.load(open(D / "fr" / "communes-arrondissement-municipal.json"))
deps_api = json.load(open(D / "fr" / "departements.json"))
geo_fr = json.load(open(D / "fr" / "dep-simple.geojson"))
dep_name = {d["code"]: d["nom"] for d in deps_api}
for ft in geo_fr["features"]:
    dep_name.setdefault(ft["properties"]["code"], ft["properties"]["nom"])
dep_name.update({"971": "Guadeloupe", "972": "Martinique", "973": "Guyane", "974": "La Réunion", "976": "Mayotte"})
com, dep_pts, com_by_name = {}, collections.defaultdict(list), collections.defaultdict(list)
for c in communes:
    if not c.get("centre"):
        continue
    lon, lat = c["centre"]["coordinates"]
    com[c["code"]] = (lat, lon, c["nom"], c["codeDepartement"])
    dep_pts[c["codeDepartement"]].append((lat, lon))
    com_by_name[(c["codeDepartement"], norm(c["nom"]))].append((lat, lon, c["nom"]))
dep_centre = {k: (statistics.fmean(p[0] for p in v), statistics.fmean(p[1] for p in v)) for k, v in dep_pts.items()}


def parse_insee(code):
    """FR-25-155-001 -> '25155' ; EMB-35360C -> '35360'."""
    s = re.sub(r"^(FR|EMB)-", "", code.upper())
    s = re.sub(r"^2-([AB])-", r"2\1-", s)
    toks = s.split("-")
    if len(toks) >= 2 and re.fullmatch(r"(\d{2}|2[AB]|\d{3})", toks[0]) and re.fullmatch(r"\d{2,3}", toks[1]) \
            and len(toks[0] + toks[1]) == 5:
        insee = toks[0] + toks[1]
    else:
        m = re.match(r"^(\d{5}|2[AB]\d{3})", toks[0])
        insee = m.group(1) if m else None
    dept = None
    if insee:
        dept = insee[:3] if insee.startswith("97") else insee[:2]
    elif re.fullmatch(r"(\d{2}|2[AB])", toks[0]):
        dept = toks[0]
    return insee, dept


def norm_agr(s):
    s = s.upper()
    s = re.sub(r"\bCE\b", "", s)
    s = s.replace("FR", "")
    return re.sub(r"[^0-9A-Z]", "", s)


def norm_code(code):
    return re.sub(r"[^0-9A-Z]", "", re.sub(r"^FR-", "", code.upper()))


ac = collections.defaultdict(list)
with open(D / "fr" / "alimconfiance.csv", encoding="utf-8-sig", newline="") as fh:
    for r in csv.DictReader(fh, delimiter=";"):
        a = (r.get("agrement") or "").strip()
        if a:
            ac[norm_agr(a)].append(r)


def ac_site(rows):
    pts = []
    for r in rows:
        m = re.match(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$", (r.get("geores") or "").strip())
        if m:
            pts.append((float(m.group(1)), float(m.group(2))))
    if not pts:
        return None, None
    commune = next((r["libelle_commune"] for r in rows if r.get("libelle_commune")), None)
    return (statistics.median(p[0] for p in pts), statistics.median(p[1] for p in pts)), commune


# ------------------------------------------------------------------ store export
plants = json.load(open(D / "store" / "plants.json"))["rows"]
fams_rows = json.load(open(D / "store" / "fams.json"))["rows"]
recall_rows = json.load(open(D / "store" / "recalls.json"))["rows"]
lists = {}
for fn in ("plants_eu.json", "plants_fr.json"):
    lists.update(json.load(open(D / fn))["plants"])
fam_by = collections.defaultdict(list)
for r in fams_rows:
    fam_by[r["code"]].append((r["n"], r["fam"]))
top_fam = {k: [f for _, f in sorted(v, key=lambda x: (-x[0], x[1]))[:3]] for k, v in fam_by.items()}

region_pt = {}
for k, name in ES_PROV.items():
    region_pt[("ES", k)] = capital_pt("ES", name)
for k, name in DE_LAND.items():
    region_pt[("DE", k)] = capital_pt("DE", name)
missing_regions = [k for k, v in region_pt.items() if not v]

out, unplaced = [], []
how = collections.Counter()
for p in plants:
    code, cc = p["code"], (p["country"] or "")
    if cc not in COUNTRIES or (cc == "FR" and not re.match(r"^(FR|EMB)-", code)):
        unplaced.append(code); how[("??", "unplaced")] += 1
        continue
    iso, cname_country, clat, clon = COUNTRIES[cc]
    off = lists.get(code) or {}
    name = (p.get("name") or "").strip() or None
    town = (p.get("town") or off.get("town") or "").strip() or None
    rec = {"c": code, "k": "a" if p["kind"] == "approved" else "p", "p": p["n_products"] or 0, "f": p["n_families"] or 0,
           "b": p["n_brands"] or 0, "r": p["n_recalls"] or 0, "fam": top_fam.get(code, [])}
    if iso != "FR":
        rec["co"] = iso
    pt, q = None, None
    if iso == "FR":
        insee, dept = parse_insee(code)
        if insee and insee.startswith("20") and insee not in com:   # pre-1976 Corsica code -> 2A / 2B
            alt = [c for c in ("2A" + insee[2:], "2B" + insee[2:]) if c in com]
            if len(alt) == 1:
                insee = alt[0]
        if insee and insee in com:
            lat, lon, cm, dept = com[insee]
            pt, q, town = (lat, lon), "c", cm
        elif dept and dept in dep_centre:
            # new: the town or postcode of the official list, inside the same département
            hit, hq = None, None
            if off.get("town"):
                cand = com_by_name.get((dept, norm(off["town"])))
                if cand:
                    hit, hq = (cand[0][0], cand[0][1]), "c"; town = cand[0][2]
            if not hit and off.get("postcode"):
                z = postcode_pt("FR", off["postcode"])
                if z and hav_km(z, dep_centre[dept]) < 150:
                    hit, hq = z, "z"
            if hit:
                pt, q = hit, hq
            else:
                pt, q, town = dep_centre[dept], "r", town if off.get("town") else None
        if dept:
            rec["d"] = dept
        if p["kind"] == "approved" and pt:
            rows = ac.get(norm_code(code))
            if rows:
                site, acom = ac_site(rows)
                if site and 41 < site[0] < 52 and -6 < site[1] < 10 and (q == "r" or hav_km(pt, site) <= 25):
                    pt, q = site, "s"
                    if not town:
                        town = acom
        if not pt:
            unplaced.append(code); how[(iso, "unplaced")] += 1
            continue
    else:
        near = postcode_pt(iso, off.get("postcode"))
        if town:
            pt = city_pt(iso, town, near)
            q = "c" if pt else None
        if not pt and near:
            pt, q = near, "z"
        if not pt and iso == "IE" and town:
            m = re.match(r"^(?:co\.?|county)\s+(.+)$", town.strip(), re.I)
            if m:
                pt = city_pt("IE", m.group(1))
                q = "r" if pt else None
        if not pt:
            m = re.match(r"^ES-.*-([A-Z]{1,2})C?$", code) if iso == "ES" else re.match(r"^DE-([A-Z]{2})-", code) if iso == "DE" else None
            if m and region_pt.get((iso, m.group(1))):
                pt, q = region_pt[(iso, m.group(1))], "r"
        if not pt:
            pt, q = (clat, clon), "n"
    rec["la"], rec["lo"], rec["q"] = round(pt[0], 5), round(pt[1], 5), q
    if town:
        rec["cm"] = town if not town.isupper() else town.title()
    if name:
        rec["n"] = name
    how[(iso, q)] += 1
    out.append(rec)

# spread the plants that share one point (same town centre, region or country centre) on a small golden-angle spiral:
# about 300 m apart around a town, wider around a region or a country centre so the pile stays readable
by_pt = collections.defaultdict(list)
for r in out:
    if r["q"] != "s":
        by_pt[(r["la"], r["lo"], r["q"])].append(r)
for (la, lo, q), group in by_pt.items():
    if len(group) < 2:
        continue
    group.sort(key=lambda r: (-r["p"], r["c"]))
    step = {"n": 2.2, "r": 1.2}.get(q, 0.32)
    for i, r in enumerate(group):
        ang = i * 2.399963
        rad = step * math.sqrt(i + 0.5)
        r["la"] = round(la + (rad / 111.32) * math.sin(ang), 5)
        r["lo"] = round(lo + (rad / (111.32 * math.cos(math.radians(la)))) * math.cos(ang), 5)

# ------------------------------------------------------------------ recalls by département and by country
plant_of = {r["c"]: r for r in out}
dept_recalls, country_recalls, country_recalls_fr = collections.defaultdict(set), collections.defaultdict(set), collections.defaultdict(set)
linked, linked_fr = set(), set()
for e in recall_rows:
    r = plant_of.get(e["code"])
    if not r:
        continue
    iso = r.get("co", "FR")
    linked.add(e["rid"])
    country_recalls[iso].add(e["rid"])
    if (e.get("rc") or "FR") == "FR":
        linked_fr.add(e["rid"])
        country_recalls_fr[iso].add(e["rid"])
    if iso == "FR" and r.get("d"):
        dept_recalls[r["d"]].add(e["rid"])
dept_plants = collections.Counter(r["d"] for r in out if r.get("d"))
departments = [{"code": d, "name": dep_name.get(d, d), "recalls": len(dept_recalls.get(d, ())), "plants": dept_plants.get(d, 0)}
               for d in sorted(set(dept_plants) | set(dept_recalls))]
top_dept = max(departments, key=lambda x: x["recalls"])

countries = []
for iso in sorted({r.get("co", "FR") for r in out}):
    rows = [r for r in out if r.get("co", "FR") == iso]
    qq = collections.Counter(r["q"] for r in rows)
    name = next(v[1] for v in COUNTRIES.values() if v[0] == iso)
    countries.append({"code": iso, "name": name, "plants": len(rows), "approved": sum(1 for r in rows if r["k"] == "a"),
                      "products": sum(r["p"] for r in rows), "recalls": len(country_recalls.get(iso, ())),
                      "recalls_fr": len(country_recalls_fr.get(iso, ())), "named": sum(1 for r in rows if r.get("n")),
                      "site": qq["s"], "town": qq["c"], "postcode": qq["z"], "region": qq["r"], "centre": qq["n"],
                      "by_town_pct": round(100 * (qq["s"] + qq["c"]) / len(rows), 1),
                      "precise_pct": round(100 * (qq["s"] + qq["c"] + qq["z"]) / len(rows), 1)})
countries.sort(key=lambda c: -c["plants"])

n_app = sum(1 for r in out if r["k"] == "a")
qall = collections.Counter(r["q"] for r in out)
stats = {"generated": datetime.date.today().isoformat(), "plants": len(out), "approved": n_app, "packagers": len(out) - n_app,
         "countries": len(countries), "plants_abroad": sum(1 for r in out if r.get("co")),
         "recalls_linked": len(linked), "recalls_linked_fr": len(linked_fr), "named": sum(1 for r in out if r.get("n")),
         "site": qall["s"], "town": qall["c"], "postcode": qall["z"], "region": qall["r"], "centre": qall["n"],
         "unplaced": len(unplaced), "top_dept": top_dept,
         "by_town_pct": round(100 * (qall["s"] + qall["c"]) / len(out), 1)}
out.sort(key=lambda r: (-r["p"], r["c"]))
def _nodash(o):   # the project writes no long dash, even in names copied from official lists
    if isinstance(o, str): return o.replace("\u2014", "-").replace("\u2013", "-")
    if isinstance(o, list): return [_nodash(x) for x in o]
    if isinstance(o, dict): return {k: _nodash(v) for k, v in o.items()}
    return o
out = _nodash(out)
json.dump({"stats": stats, "countries": countries, "departments": departments, "plants": out},
          open(OUT / "map.json", "w", encoding="utf-8"), separators=(",", ":"), ensure_ascii=False)

# ------------------------------------------------------------------ base map: European countries (Natural Earth)
def simplify(ring, tol):
    """Douglas-Peucker on a ring of [lon, lat], tolerance in degrees."""
    if len(ring) < 5:
        return ring
    keep = [False] * len(ring)
    keep[0] = keep[-1] = True
    stack = [(0, len(ring) - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = ring[a]; bx, by = ring[b]
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy) or 1e-12
        best, bi = -1, None
        for i in range(a + 1, b):
            px, py = ring[i]
            dd = abs(dy * px - dx * py + bx * ay - by * ax) / L if (dx or dy) else math.hypot(px - ax, py - ay)
            if dd > best:
                best, bi = dd, i
        if bi is not None and best > tol:
            keep[bi] = True
            stack += [(a, bi), (bi, b)]
    return [p for p, k in zip(ring, keep) if k]


ne = json.load(open(DL / "ne_50m_admin_0_countries.geojson"))
feats = []
W, S, E, N = -26, 33, 46, 72
for ft in ne["features"]:
    pr = ft["properties"]
    iso = pr.get("ISO_A2_EH") or pr.get("ISO_A2")
    g = ft["geometry"]
    polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    keep = []
    for poly in polys:
        xs = [c[0] for c in poly[0]]; ys = [c[1] for c in poly[0]]
        if max(xs) < W or min(xs) > E or max(ys) < S or min(ys) > N:
            continue
        rings = []
        for ring in poly:
            rr = [[round(x, 3), round(y, 3)] for x, y in simplify(ring, 0.02)]
            if len(rr) >= 4:
                rings.append(rr)
        if rings:
            keep.append(rings)
    if keep:
        feats.append({"type": "Feature", "properties": {"iso": iso, "name": pr.get("NAME_EN") or pr.get("NAME")},
                      "geometry": {"type": "MultiPolygon", "coordinates": keep}})
json.dump({"type": "FeatureCollection", "features": feats}, open(OUT / "europe.geojson", "w"), separators=(",", ":"))
(OUT / "departements.geojson").write_text((D / "fr" / "dep-simple.geojson").read_text())

json.dump({"unplaced": unplaced, "missing_regions": missing_regions,
           "by_country": {f"{a}:{b}": n for (a, b), n in sorted(how.items())}},
          open(ROOT / "map-build-report.json", "w"), indent=1)
print(json.dumps(stats, ensure_ascii=False, indent=1))
print("missing regions:", missing_regions)
for c in countries:
    print(f"{c['code']} {c['plants']:5d}  town {c['by_town_pct']:5.1f}%  precise {c['precise_pct']:5.1f}%  "
          f"site {c['site']} town {c['town']} postcode {c['postcode']} region {c['region']} centre {c['centre']}  recalls {c['recalls']}")
