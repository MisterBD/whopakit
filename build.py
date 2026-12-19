"""Build the Whopakit Relate store from Open Food Facts + RappelConso + the European recall files.

Usage: RELATE_TELEMETRY=0 python build.py [extract.tsv.gz]

Inputs, all in data/extract/: off-plants-extract-v2.tsv.gz (Open Food Facts products with an EU plant code),
rappelconso.json.gz (RappelConso notices) and, optional, off-scores.tsv.gz (Nutri-Score, NOVA, Green-Score,
allergens; made by scripts/extract_scores.py) and off-additives.tsv.gz (additives, ingredient analysis; made by
scripts/extract_additives.py). Side files in data/: additives_*.json (additive reference, risk levels, sources),
plants_eu.json, plants_fr.json (official names and towns of approved plants) and recall_titles_en.json (English
titles of the notices in other languages).
Optional, not in this repository (docs/EUROPE.md): the European recall files, one <cc>-<source>.jsonl per source in
data/raw/recalls-eu/ (SP_RECALLS_EU to read another folder), and the links read on their pack photos,
<cc>-<source>.links.jsonl in data/raw/recalls-links/ (SP_RECALLS_LINKS). Without them the build keeps the French
notices only, and leaves data/recall_details_eu.json as it is.
Output: store/sameplant.rl, or the path in SP_STORE_OUT.
"""
import csv, datetime, gzip, json, os, re, sys, time, unicodedata, collections

os.environ.setdefault("RELATE_TELEMETRY", "0")
import relate

HERE = os.path.dirname(os.path.abspath(__file__))
PREP = os.path.join(HERE, "data", "extract")
STORE = os.environ.get("SP_STORE_OUT") or os.path.join(HERE, "store", "sameplant.rl")
SCORES = os.path.join(PREP, "off-scores.tsv.gz")  # Nutri-Score, NOVA, Green-Score, allergens (extract_scores.py)
ADDITIVES = os.path.join(PREP, "off-additives.tsv.gz")  # additives, ingredient analysis (extract_additives.py)
ADD_DATA = {k: os.path.join(HERE, "data", f"additives_{k}.json") for k in ("ref", "risk", "sources")}
# build-meta.json is read by the live server: a build into another store (SP_STORE_OUT) writes its meta beside it
META = os.environ.get("SP_META_OUT") or (os.path.splitext(STORE)[0] + "-build-meta.json" if os.environ.get("SP_STORE_OUT")
                                         else os.path.join(HERE, "store", "build-meta.json"))
BATCH = 5000
# v10 layers, off by default: without SP_LAYERS the build writes the v9 store, node for node.
#   SP_LAYERS=groups,ingredients   corporate groups (layer_groups.py) and ingredients + ingredient alerts
#                                  (layer_ingredients.py); their own settings are described in those two files
#                                  (SP_INGREDIENT_CUT=proposed|lean|full, strict links by default, SP_GROUPS_STRICT...)
LAYERS = {x.strip() for x in (os.environ.get("SP_LAYERS") or "").replace(" ", ",").split(",") if x.strip()}
if LAYERS - {"groups", "ingredients"}:
    raise SystemExit(f"SP_LAYERS: unknown layer(s) {sorted(LAYERS - {'groups', 'ingredients'})}, use groups,ingredients")

csv.field_size_limit(min(sys.maxsize, 2**31 - 1))  # sys.maxsize overflows a C long on Windows

# ---------------------------------------------------------------- normalisation
SUFFIX = r"(?:ce|ec|eg|ek|ey|es|eu|ue|eb|ez|we|ef|ev|eo|ee|eü)"
FR_RE = re.compile(r"(?<![0-9a-z])(?:fr[\s.\-_]*)?(\d{2}|2a|2b)[\s.\-_]*(\d{3})[\s.\-_]*(\d{3})(?![0-9])")
EMB_RE = re.compile(r"emb[\s.\-_]*([0-9][0-9ab][0-9]{3}[a-z]?)(?![0-9a-z])")
GEN_RE = re.compile(r"^([a-z]{2})[\s.\-_/]+([a-z0-9][a-z0-9\s.\-_/]*?)[\s.\-_/]+" + SUFFIX + r"$")

# v9, other European oval marks found anywhere in the string, several per string, EC suffix optional: German
# "DE BY 12345 EG" / "DE NW-10234 EG", Austrian "AT 12345 EG", UK "UK AB123 EC" and post-Brexit "UK AB123" / "GB AB123",
# Italian "IT 1234 L CE", Spanish "ES 10.12345/M CE", Polish "PL 12345678 WE", Belgian "BE B123 EG", Dutch "NL Z-3018 EG",
# Swiss "CH 1234", EFTA "IS A973 EFTA", glued "PL22050601UE". French marks stay with FR_RE.
EU_CC = set("at be bg ch cy cz de dk ee el es fi gb gr hr hu ie is it li lt lu lv mt nl no pl pt ro rs se si sk uk".split())
MARK_END = set("ce ec eg ek ey es eu ue eb ez we ef ev eo ee eü ke eec ewg cee eeg efta eøs ees".split())
# Cyrillic and Greek letters printed in marks (BG "ЕО", GR "ΕΚ", "GR 02-ΚΝ-07"), read as the Latin letters they look like
LOOKALIKE = str.maketrans("еоскαβεζηικμνορτυχ", "eockabezhikmnoptyx")
# Spanish registry number printed without ES and CE: "26.01038/SO", "RGSEAA 40.012345/B"
ES_BARE = re.compile(r"(?<![0-9a-z])(\d{2})\.(\d{4,6})\s?/\s?([a-z]{1,3})(?![a-z])")
# Polish veterinary number (WNI) printed without PL: "WNI 12190301", "weterynaryjny numer identyfikacyjny: 12190301"
PL_LABEL = r"(?:wni|weterynaryjn\w*\s+numer\w*(?:\s+identyfikacyjn\w*)?|numer\w*\s+weterynaryjn\w*)"
PL_BARE = re.compile(r"(?<![a-z0-9])" + PL_LABEL + r"\s*:?\s*(?:pl\s*)?(\d{8})(?!\d)")
CC_ALIAS = {"GB": "UK", "UK": "GB", "EL": "GR", "GR": "EL"}  # OFF holds both spellings
CC_WORDS = {"italia": "it"}   # the old oval, "ITALIA 42/012 CEE"
IT_ACTIVITY = {"loa", "cdm", "csm", "gel"}   # 3-letter activity codes of the Italian register ("UE IT 1044 LOA")
MARK_SPLIT = re.compile(r"[,;|+\n]|\s/\s|\s(?:et|und|and|oder|or|ou|y|en|e|i|og|och)\s")
GLUED_CC = re.compile(r"^(" + "|".join(sorted(EU_CC)) + r")(\d[a-z0-9]*)$")
GLUED_UK = re.compile(r"^(uk|gb)([a-z]{2}\d{2,4}[a-z]?)$")
GLUED_IT = re.compile(r"^(it)([a-z][a-z0-9]*\d[a-z0-9]*)$")   # "ITK034XUE", "ITS5L51"
GLUED_END = re.compile(r"^([a-z0-9]*\d)(ce|ec|eg|eu|ue|we|ek|eb|ez|ef)$")
OTHER_CC_BEFORE = re.compile(r"(?<![a-z0-9])(?:" + "|".join(sorted(EU_CC)) + "|" + PL_LABEL + r")[\s.\-_:/]*$")


def eu_marks(s):
    """Oval marks of the other European countries in a lowercased string: [(key, country, 'approved')], keys written the
    way the Open Food Facts tags are turned into plant codes (country, then the printed parts joined by dashes). When the
    print splits letters and digits ("UK KU 006 EC"), the same code without its inner dashes follows ("UK-KU006"):
    Open Food Facts holds both spellings."""
    s = s.translate(LOOKALIKE)
    res = [(f"ES-{m.group(1)}-{m.group(2)}-{m.group(3).upper()}", "ES", "approved") for m in ES_BARE.finditer(s)]
    res += [(f"PL-{m.group(1)}", "PL", "approved") for m in PL_BARE.finditer(s)]
    for seg in MARK_SPLIT.split(s):
        toks = [(m.group(0), m.start(), m.end()) for m in re.finditer(r"[a-z0-9üøæå]+", seg)]
        i = 0
        while i < len(toks):
            t, a, _ = toks[i]
            cc, first = None, []
            if t in EU_CC or t in CC_WORDS:
                cc = CC_WORDS.get(t, t)
            else:
                g = GLUED_CC.match(t) or GLUED_UK.match(t)
                if not g and len(t) >= 5:
                    g = GLUED_IT.match(t)
                if g:
                    cc, first = g.group(1), [g.group(2)]
            if not cc:
                i += 1
                continue
            parts, end, j = list(first), False, i + 1
            while j < len(toks) and len(parts) < 6:
                u = toks[j][0]
                has_digit = any(ch.isdigit() for p in parts for ch in p)
                if u in MARK_END and has_digit:
                    end = True; j += 1
                    break
                if u.isalpha() and len(u) > 2:
                    # Italian activity codes after the number ("UE IT 1044 LOA", "IT 467 CDM"), at the end of the mark
                    if cc == "it" and u in IT_ACTIVITY and has_digit and (j + 1 == len(toks) or toks[j + 1][0] in MARK_END):
                        parts.append(u); j += 1
                        continue
                    break
                if u in EU_CC and j + 1 < len(toks) and any(ch.isdigit() for ch in toks[j + 1][0]):
                    if has_digit:
                        break  # the next mark starts
                    if cc != "de":  # German states keep their letters ("DE BE 10001 EG" is Berlin)
                        parts = None  # "is IE 4008 EC": the first two letters were a word, the mark starts here
                        break
                parts.append(u); j += 1
            if parts is None:
                i = j
                continue
            if parts:
                g = GLUED_END.match(parts[-1])
                if g and len(g.group(1)) >= 3:
                    parts[-1], end = g.group(1), True
                elif first and cc == "it" and re.match(r"^[a-z0-9]{3,}(ue|ce)$", parts[-1]):
                    parts[-1], end = parts[-1][:-2], True   # "ITK034XUE": IT K034X UE
            if cc == "pl" and parts and all(p.isdigit() for p in parts) and sum(len(p) for p in parts) == 8:
                parts = ["".join(parts)]   # "PL 1219 0301 WE": a Polish number is always 8 digits
            digits = sum(ch.isdigit() for p in parts for ch in p)
            before = seg[:a].rstrip()
            prev = toks[i - 1][0] if i else ""
            at_start = not before or before[-1] in ":(#" or (prev in MARK_END if i else True)
            # any digit count after "UE IT" / "CE IT" ("UE IT 17"), and for an Italian mark that fills its field ("IT Q8C3N")
            relaxed = prev in ("ue", "ce", "ec", "eu") or (cc == "it" and at_start and j == len(toks))
            need = 1 if end or relaxed else 3
            if parts and digits >= need and (end or at_start):
                key = cc.upper() + "-" + "-".join(p.upper() for p in parts)
                keys = [key] + ([cc.upper() + "-" + "".join(p.upper() for p in parts)] if len(parts) > 1 else [])
                alias = CC_ALIAS.get(cc.upper())
                for k in keys + ([alias + k[2:] for k in keys] if alias else []):
                    res.append((k, k[:2], "approved"))
                i = j
            else:
                i += 1
    return res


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
        if not m.group(0).startswith("fr") and (OTHER_CC_BEFORE.search(s2[:m.start()]) or (
                re.search(r"\d{6}$", m.group(0)) and re.match(r"\s?/\s?[a-z]{1,3}(?![a-z])", s2[m.end():]))):
            continue  # v9: "PL 12345678 WE" is Polish and "40.012345/B" Spanish, not FR-12-345-678 / FR-40-012-345
        out.append((f"FR-{m.group(1).upper()}-{m.group(2)}-{m.group(3)}", "FR", "approved"))
    if not out:
        m = GEN_RE.match(s2.strip())
        if m:
            num = re.sub(r"[\s.\-_/]+", "-", m.group(2)).strip("-").upper()
            cc = m.group(1).upper()
            out.append((f"{cc}-{num}", cc, "approved"))
    out += eu_marks(s2)  # v9: appended after the v8 keys, which keep their place (codes[0] is the search prefix)
    seen, res = set(), []
    for k in out:
        if k[0] not in seen:
            seen.add(k[0]); res.append(k)
    return res


def slug(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


# An elided article is written with a straight apostrophe ("L'Étal", Open Food Facts tag l-etal-du-boucher), a curly
# one ("L’Étal", tag letal-du-boucher) or none ("Daucy" beside "D'aucy"). name_key glues the article to its word, so
# that the three give one key (eighth review: L'Étal du Boucher and L'Étal du Volailler were each split in two brand
# families). But a name without the apostrophe may be another name: "Loiseau" is a family name, not Auchan's
# "L'Oiseau" (ninth review, notice 23567 of the Fromagerie Loiseau). Two names are compared on name_key only when both
# texts write the elided article with its apostrophe, or when the data corroborates the pair (a product carrying both
# names, a plant making products of both, one owner group).
ELISION = re.compile(r"(?:^|(?<=-))(l|d|j|qu|dell|all|nell|sull|dall)-(?=[aeiouyh])")
APOSTROPHE = re.compile(r"['’‘ʼ´`]|(?<=[^\W\d_])¿(?=[^\W\d_])")   # "Terre d¿Italia": the source broke the ’
ELIDED_WRITTEN = re.compile(r"(?i)(?:^|[^\w])(?:l|d|j|qu|dell|all|nell|sull|dall)\s?(?:['’‘ʼ´`]|¿(?=[^\W\d_]))\s?"
                            r"(?=[^\W\d_])")


def name_key(s):
    """slug of a name, the elided article glued to its word: name_key("L'Étal") == name_key("L’Étal") == "letal"."""
    return ELISION.sub(r"\1", slug(s))


def plain(s):
    """slug of a name as written, every apostrophe a separator: plain("L’Étal") == plain("L'Étal") == "l-etal", but
    plain("Letal") == "letal" (slug drops the curly apostrophe and glues the article: slug("L’Étal") == "letal")."""
    return slug(APOSTROPHE.sub("'", s or ""))


def elided_written(s):
    """The text writes an elided article with its apostrophe: "L'Oiseau", "L’étal", "Grillon D’or", "Terre d¿Italia"."""
    return bool(ELIDED_WRITTEN.search(s or ""))


def brand_texts(b):
    """The texts a brand is written with in Open Food Facts (load_off keeps them), or its name."""
    return b.get("texts") or [b["name"] or ""]


def owner_groups():
    """family key -> owner groups (the root of the PART_OF chain) from the corporate files, links read in a register
    only: a link matched by name would corroborate a name by itself. Empty when the files are absent."""
    try:
        import layer_groups
        owned, part_of = layer_groups._read("owned_by.jsonl"), layer_groups._read("part_of.jsonl")
    except (OSError, ImportError, ValueError):
        return {}
    parent = {r["company"]: r["parent"] for r in part_of}
    out = collections.defaultdict(set)
    for r in owned:
        if layer_groups.NAME_MATCH.search(r.get("source") or ""):
            continue
        cur, seen = r["company"], [r["company"]]
        while cur in parent and parent[cur] not in seen and len(seen) < 16:
            cur = parent[cur]
            seen.append(cur)
        out[r["family"]].add(cur)
    return out


def merge_elided_families(families, in_family, has_brand, brands, made_at=(), groups=None, why=None):
    """Families whose keys differ only by the elided article become one (in place), when the Open Food Facts texts of
    both write the article with its apostrophe, or when the data corroborates the pair: a product carrying both
    brands (barcode), a plant making products of both (approval number), one owner group (groups: family -> groups).
    The family kept is one written with the apostrophe, the straight apostrophe key first (l-etal-du-boucher, the key of
    the static pages), then the one with more products; the other key stays a brand of it, so that the API still
    resolves it. Returns {old: kept}; why, when given, gets {old: "apostrophe" | "barcode" | "plant" | "group"}."""
    fam_of = dict(in_family)
    prods = collections.defaultdict(set)
    for c, b in has_brand:
        prods[fam_of[b]].add(c)
    written = {fam_of[bk] for bk, b in brands.items() if bk in fam_of and any(map(elided_written, brand_texts(b)))}
    written |= {fk for fk, f in families.items() if elided_written(f.get("name"))}
    plants_of = collections.defaultdict(set)
    for c, k in made_at:
        plants_of[c].add(k)

    def corroborated(a, b):
        if prods[a] & prods[b]:
            return "barcode"
        pa = set().union(*(plants_of[c] for c in prods[a])) if prods[a] else set()
        if pa and pa & (set().union(*(plants_of[c] for c in prods[b])) if prods[b] else set()):
            return "plant"
        if groups and groups.get(a, set()) & groups.get(b, set()):
            return "group"
        return None
    groups_by_key = collections.defaultdict(set)
    for fk in families:
        groups_by_key[ELISION.sub(r"\1", fk)].add(fk)
    remap = {}
    for fks in groups_by_key.values():
        if len(fks) > 1:
            keep = max(fks, key=lambda k: (k in written, bool(ELISION.search(k)), len(prods[k]), k))
            for k in sorted(fks - {keep}):
                how = "apostrophe" if k in written and keep in written else corroborated(k, keep)
                if how:
                    remap[k] = keep
                    if why is not None:
                        why[k] = how
    if remap:
        moved = {(b, remap.get(f, f)) for b, f in in_family}
        in_family.clear()
        in_family.update(moved)
        for k in remap:
            families.pop(k, None)
    return remap


# the families merged by merge_elided_families in this build: {old key: {"into": kept key, "why": ...}} (build meta)
MERGED_FAMILIES = {}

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


def eu14_names(field):
    """English allergen names ("milk", "sesame seeds", "sulphur dioxide and sulphites"...) to EU 14 keys."""
    names = {re.sub(r"[^a-z]+", "-", n.strip().lower()).strip("-") for n in (field or "").split(",")}
    return [a for a in EU14 if a in names]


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
            p["traces"] = eu14(row.get("traces_tags"))
            # The dump's "allergens" tag column is often empty while "allergens_en" (English names) is filled;
            # allergens_en also repeats the traces, so names that are only traces are left out.
            named = eu14_names(row.get("allergens_en"))
            p["allergens"] = [a for a in EU14 if a in eu14(row.get("allergens")) or (a in named and a not in p["traces"])]
            p["has_allergen_info"] = bool(p["allergens"] or p["traces"])
    print("scores merged:", n)


ANALYSIS = {"palm_oil": {"en:palm-oil": "yes", "en:palm-oil-free": "no", "en:may-contain-palm-oil": "maybe",
                        "en:palm-oil-content-unknown": "unknown"},
            "vegan": {"en:vegan": "yes", "en:non-vegan": "no", "en:maybe-vegan": "maybe", "en:vegan-status-unknown": "unknown"},
            "vegetarian": {"en:vegetarian": "yes", "en:non-vegetarian": "no", "en:maybe-vegetarian": "maybe",
                           "en:vegetarian-status-unknown": "unknown"}}


def merge_additives(products, made_at):
    """Additives layer (extract_additives.py side file + data/additives_*.json). Sets additive and score fields on the
    products and returns the Additive and Source nodes, CONTAINS and EVIDENCE edges, and per-plant aggregates.
    Missing files: returns None and the store is built exactly as before."""
    if not all(os.path.exists(f) for f in [ADDITIVES] + list(ADD_DATA.values())):
        print("additives: none")
        return None
    from additives import score_parts, LEVELS  # pure python, same folder
    ref = json.load(open(ADD_DATA["ref"], encoding="utf-8"))["additives"]
    risk = json.load(open(ADD_DATA["risk"], encoding="utf-8"))["additives"]
    sources = json.load(open(ADD_DATA["sources"], encoding="utf-8"))["sources"]

    def canon(tag):
        k = tag.split(":", 1)[1] if ":" in tag else tag
        c = "E" + k[1:] if re.match(r"^e\d", k) else k
        return c if c in ref else None

    rank = {lvl: i for i, lvl in enumerate(LEVELS)}
    prod_add, seen = {}, set()
    with gzip.open(ADDITIVES, "rt", encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            code = row["code"]
            p = products.get(code)
            if not p or code in seen:  # the OFF dump repeats a few codes: keep the first row
                continue
            seen.add(code)
            has = row.get("has_ingredients") == "1"
            codes = {canon(t.strip()) for t in (row.get("additives_tags") or "").split(",") if t.strip()} - {None}
            codes -= {par for c in codes for par in ref[c]["parents"]}  # E450 listed with E450i counts once
            p["has_ingredients"] = has
            if has:
                prod_add[code] = sorted(codes)
            tags = {t.strip() for t in (row.get("ingredients_analysis_tags") or "").split(",")}
            for k, m in ANALYSIS.items():
                p[k] = next((v for t, v in m.items() if t in tags), "")
    n_score = 0
    for code, p in products.items():
        has = p.setdefault("has_ingredients", False)
        for k in ANALYSIS:
            p.setdefault(k, "")
        codes = prod_add.get(code, [])
        risks = [risk[c]["risk"] if c in risk else "none known" for c in codes]
        p["additive_codes"] = codes
        p["additives_n"] = len(codes) if has else None
        p["additive_risk_max"] = (max(risks, key=rank.get) if risks else "none known") if has else ""
        sc = score_parts(p["nutriscore"], p["nova"], risks, has)
        p.update(our_score=sc["score"], our_score_band=sc["band"], our_score_parts=sc["parts_known"],
                 our_score_nutrition=sc["parts"]["nutrition"], our_score_additives=sc["parts"]["additives"],
                 our_score_processing=sc["parts"]["processing"])
        n_score += sc["score"] is not None
    contains = {(c, a) for c, codes in prod_add.items() for a in codes}
    # ---- per-plant aggregates (products with a known ingredient list only)
    plant_prods = collections.defaultdict(set)
    for c, k in made_at:
        plant_prods[k].add(c)
    plant_agg = {}
    for k, ps in plant_prods.items():
        info = [products[c] for c in ps if products[c]["has_ingredients"]]
        risky = sum(1 for p in info if p["additive_risk_max"] in ("moderate", "high"))
        scored = [products[c]["our_score"] for c in ps if products[c]["our_score"] is not None]
        plant_agg[k] = {"code": k, "info": len(info), "risky": risky,
                        "high": sum(1 for p in info if p["additive_risk_max"] == "high"),
                        "share": round(risky / len(info), 4) if info else None,
                        "score_n": len(scored), "score_avg": round(sum(scored) / len(scored), 1) if scored else None}
    # ---- Additive nodes (only those found in our products), Source nodes, EVIDENCE edges
    add_prods, add_plants = collections.Counter(), collections.defaultdict(set)
    for c, a in contains:
        add_prods[a] += 1
    prod_plants = collections.defaultdict(set)
    for c, k in made_at:
        prod_plants[c].add(k)
    for c, a in contains:
        add_plants[a] |= prod_plants[c]
    additives = []
    for a in sorted(add_prods):
        r, rk = ref[a], risk.get(a, {})
        node = {"code": a, "tag": r["tag"], "name": r["names"].get("en") or a, "classes": r["classes"],
                "risk": rk.get("risk", "none known"), "risk_rank": rk.get("rank", 0), "reasons": rk.get("reasons", []),
                "efsa_url": r["efsa"]["url"] or "", "efsa_adi": r["efsa"]["adi_mg_per_kg_bw"] or "",
                "efsa_overexposure": r["efsa"]["overexposure_risk"] or "",
                "n_products": add_prods[a], "n_plants": len(add_plants[a])}
        for lg in ("fr", "de", "es", "it", "pl", "nl", "pt"):
            node["name_" + lg] = r["names"].get(lg) or ""
        additives.append(node)
    keep = {a["code"] for a in additives}
    src_rows = [{"id": s["id"], "title": s["title"], "year": s["year"], "url": s.get("url") or "", "kind": s["kind"],
                 "body": s.get("body") or "", "journal": s.get("journal") or "", "doi": s.get("doi") or "",
                 "finding": s.get("finding") or "", "verified_via": s.get("verified_via") or ""} for s in sources]
    ev = {}
    for a in keep:
        for sg in risk.get(a, {}).get("signals", []):
            key = (a, sg["source"])
            e = ev.setdefault(key, {"a": a, "s": sg["source"], "role": "context", "signals": set(), "via": ""})
            e["signals"].add(sg["signal"])
            if sg["signal"] != "context":
                e["role"] = "concern"
            if sg.get("via"):
                e["via"] = sg["via"]
    evidence = [dict(e, signals=None, signal=",".join(sorted(e["signals"]))) for e in ev.values()]
    for e in evidence:
        e.pop("signals")
    print(f"additives merged: {len(prod_add)} products with ingredient list, {len(contains)} CONTAINS, "
          f"{len(additives)} additives, {len(src_rows)} sources, {len(evidence)} EVIDENCE, {n_score} scored")
    return {"contains": contains, "additives": additives, "sources": src_rows, "evidence": evidence,
            "plants": plant_agg, "n_scored": n_score}


# ---------------------------------------------------------------- recalls: RappelConso + European sources (common format)
# Every source is read as records of the common format (docs/EUROPE.md): RappelConso is converted on the fly, the
# European collectors write one <cc>-<source>.jsonl per source. French ids stay the RappelConso ids (the app links by id).
RAPPELCONSO = os.path.join(PREP, "rappelconso.json.gz")
RECALLS_EU = os.environ.get("SP_RECALLS_EU") or os.path.join(HERE, "data", "raw", "recalls-eu")
# extra links read on the notices' pack photos: <cc>-<source>.links.jsonl, merged when present
RECALLS_LINKS = os.environ.get("SP_RECALLS_LINKS") or os.path.join(HERE, "data", "raw", "recalls-links")
# English titles of the notices in other languages (scripts/translate_titles.py), keyed by notice id
TITLES_EN = os.environ.get("SP_TITLES_EN") or os.path.join(HERE, "data", "recall_titles_en.json")
# lot lines of the European notices for the app's barcode index; data/recall_details.json stays RappelConso only
DETAILS_EU = os.environ.get("SP_DETAILS_EU_OUT") or (
    os.path.splitext(STORE)[0] + "-recall_details_eu.json" if os.environ.get("SP_STORE_OUT")
    else os.path.join(HERE, "data", "recall_details_eu.json"))
# what became of each status notice (a lift or a closure, seventh review): tied to its recall, left out, or rewritten
STATUS_OUT = os.environ.get("SP_STATUS_OUT") or (
    os.path.splitext(STORE)[0] + "-recall_status.json" if os.environ.get("SP_STORE_OUT")
    else os.path.join(HERE, "data", "recall_status.json"))
RC_AUTHORITY = "DGCCRF / DGAL (RappelConso)"
HAZARDS = ("microbiological", "allergen", "foreign_body", "chemical", "physical", "labelling", "other")
# Keyword maps (fr, en, de, it, es, nl, pl, pt, nordic), tried in this order: the first family that matches wins.
PATHOGEN_RE = [
    ("listeria", r"list[eé]ri"), ("salmonella", r"salmonel"),
    ("e_coli", r"\be\.?\s?coli|escherichia|\bstec\b|\bvtec\b|\behec\b|shiga"),
    ("clostridium", r"botuli|clostridi"), ("norovirus", r"norovirus"),
    # cereulide, the toxin, is not the germ (sixth review, 19/12/2026): see CEREULIDE below
    ("hepatitis_a", r"h[ée]patit[ei]s?\s*a\b|hepatitis[\s-]a\b"), ("bacillus_cereus", r"\bbacillus|cereus"),
    ("staphylococcus", r"staphylo"), ("vibrio", r"vibrio"), ("campylobacter", r"campylobact"),
    ("cronobacter", r"cronobacter|sakazakii"), ("yersinia", r"yersinia"), ("brucella", r"brucell"),
    ("shigella", r"shigell"), ("anisakis", r"anisaki"), ("toxoplasma", r"toxoplasm"),
    ("mould", r"moisissure|\bmou?lds?\b|mouldy|schimmel|muffa|\bmoho|ple[śs][ńn]|bolor|mögel|skimmel")]
# A date is a labelling issue only when the notice says it is wrong or missing: a best-before date quoted to identify
# the lot ("lot fb6808x, ddm 08/01/2029") says nothing about the cause (third review, 18/12/2026, notice 21997).
_DATE_TERM = (r"(?:date limite|date de (?:durabilit|p[ée]remption|consommation)|\bdlc\b|\bddm\b|\bdluo\b|best before"
              r"|use[- ]by|\bmhd\b|mindesthaltbar|verbrauchsdatum|scadenza|caducidad|houdbaarheidsdatum|datum)")
_DATE_BAD = (r"(?:erron|erreur|incorrect|mauvaise?s?\b|fausses?\b|faux\b|wrong|absen|manqu|missing|illisible|illegible"
             r"|non (?:pr[ée]sent|indiqu|mentionn|imprim)|au lieu|instead|too long|trop longue?|falsch|fehl|ontbreek|onjuist"
             r"|verkeerd|sbagliat|errat|mancan|d[ée]pass|expired|past (?:its|the)|abgelaufen|[üu]berschritten|scadut|caducad)")
_DATE_WRONG = rf"{_DATE_BAD}[^|]{{0,60}}{_DATE_TERM}|{_DATE_TERM}[^|]{{0,60}}{_DATE_BAD}"
# A named toxin decides the class whatever the generic category beside it says (fourth review, 19/12/2026: RappelConso
# files ochratoxin A under "autres contaminants biologiques"). Mycotoxins and marine biotoxins are chemical hazards,
# unless the notice also names a germ (then it stays microbiological, with that germ). Mould alone is not a germ here:
# "ochratoxine, une toxine de moisissure" is about the toxin.
MYCOTOXIN = (r"aflato(?:x|ks|ss)|o[ck]h?rato(?:x|ks|ss)|m[iy][ck]oto(?:x|ks|ss)|patul[ií]n|d[ée]o?xyniv|desoxiniv|deossiniv"
             r"|deoksyniw|vomito(?:x|ks)|z[ée]aral[ée]non|fumoni[sz]|\bergot|mutterkorn|claviceps|moederkoorn|cornezuelo"
             r"|sporysz|n[áa]melov|segale cornuta|\bt-?2[- ]to[xk]|\bht-?2\b|citrinin|sterigmatocyst|alternariol|tenuazon"
             r"|schimmelpilz(?:gift|tox)|alternaria\W+to[xk]|to[xk]s?y?\w*\W+(?:d['’]\s*)?alternari")
MARINE_BIOTOXIN = (r"biotox|bioto(?:ks|ss)|toxines? (?:amn[ée]sian|paralysan|diarrh[ée]iq|lipophil|marines?|asp\b|psp\b|dsp\b)"
                   r"|\b(?:asp|psp|dsp)[- ]tox|(?:amnesic|paralytic|diarrh?o?etic|neurotoxic) shellfish|shellfish poison"
                   r"|domo[ïi]c|domo[ïi]que|dom[óo]ico|domoin|saxito(?:x|ks|ss)|okada|ciguat|yessoto|azaspira|pectenoto"
                   r"|brevetox|tetrodoto|lipophil\w* (?:marine )?tox|tox\w* lipof|muschelgift")
# Natural toxins of the food itself follow the same rule (fifth review, 19/12/2026): histamine and the other biogenic
# amines of spoiled fish (RappelConso files them under "autres contaminants biologiques" or undeclared allergens, RASFF
# under "biological contaminants"), and the toxins plants make: alkaloids (tropane from datura, pyrrolizidine, opium),
# glycoalkaloids, hydrocyanic acid from cyanogenic seeds and kernels, erucic acid, coumarin, grayanotoxin, lectins.
BIOGENIC_AMINE = (r"histamin|istamin|hisztamin|histamiini|scombro[ïi]d|sgombroid|escombroid|amines? biog[èe]n"
                  r"|biogen\w* amin|ammine biogen|aminas? biog[ée]n|tyramin|cadaverin|putrescin")
PLANT_TOXIN = (r"alcalo[ïi]d|alkalo[ïi]d|alcaloiz|tropan|\bdatura|stramoni|atropin|scopolamin|hyoscyamin|pyrrolizid"
               r"|pirrolizid|pirolizyd|glyco?alcalo|glyco?alkalo|glikoalkalo|solanin|chaconin|cyanhydri|cianh[íi]dric"
               r"|cianidric|hydrocyan|\bcyanid|\bcyanur|cyanog[eè]n|zyanid|blaus[äa]ure|amygdalin|amigdalin|\bcianur"
               r"|\bcianid|\bkyanid|cyjan|opium|opioid|opi[aá]c[ée]|opiat|morphin|morfin|codein|kodein|thebain|tebain"
               r"|noscapin|papaverin|[ée]ruci(?:que|c)|erucas[äa]ure|coumarin|cumarin|grayanotox|\blectin|phasin")
# Cereulide is a toxin (sixth review, 19/12/2026, after Astra's fifth pass): the infant formula notices of 2026 speak of a
# content of cereulide that may exceed the exposure threshold, not of the bacterium. Chemical, as RASFF files it
# ("natural toxins"), with no pathogen. Bacillus cereus named only as the maker of the toxin ("a toxin produced by some
# strains of Bacillus cereus", "toksin bacillus cereusa") is no germ found in the food; named as present, it stays one.
CEREULIDE = r"c[ée]r[ée]ul[iy]d|kereulid|цереулид"
_CEREUS = r"(?:bacil+us|b\.)\s?cereus\w*"
CEREUS_AS_MAKER = (
    r"(?:produced|produite?s?|formed|secreted|s[ée]cr[ée]t[ée]e?s?|prodott[ao]|producid[ao]|produsert|wytwarzan\w*"
    r"|produkowan\w*|produciran\w*|proizvod\w*|продуцира\w*|vytv[aá][řr]en\w*)\b[^|.;]{0,40}?" + _CEREUS +
    r"|" + _CEREUS + r"\s*(?:-?\s*bakteerin\s+tuottama|geproduceerd|gebildet|produziert|kan\s+(?:også\s+)?danne"
    r"|can\s+(?:also\s+)?(?:produce|form)|kann\s+(?:auch\s+)?(?:bilden|produzieren))"
    r"|(?:toxin\w*|toksin\w*)\s+(?:(?:of|de|du|des|della|del|van|der|the|la|le|bakterije|bakterii|bacterium|bact[ée]rie"
    r"|bacteria|bakterie)\s+){0,3}" + _CEREUS +
    r"|(?:toxin\w*|toksin\w*|giftstof\w*|c[ée]r[ée]ulid\w*)[^|.;]{0,25}?\b(?:fra|from|von|van|iz)\s+(?:\w+\s+){0,2}?"
    + _CEREUS)
# the notice says the bacterium itself was not found ("toxin cereulid, bakterie prokázána nebyla")
CEREUS_NOT_FOUND = (r"bakteri\w*\s+(?:" + _CEREUS + r"\s+)?(?:prokázána nebyla|nebyla prokázána)"
                    r"|bacteri\w*\s+(?:" + _CEREUS + r"\s+)?(?:was |were )?not (?:detected|found|demonstrated)")
NAMED_TOXIN = (MYCOTOXIN + "|" + MARINE_BIOTOXIN + "|" + BIOGENIC_AMINE + "|" + PLANT_TOXIN + "|" + CEREULIDE + "|"
               + CEREUS_AS_MAKER)
# histamine poisoning looks like an allergy ("symptoms similar to those of an allergic reaction"): no allergen for all that
ALLERGY_LIKE = (r"(?:similar to|like|resembl\w*)(?: those of)? (?:an? )?allerg\w*(?: reactions?)?|allerg\w*[- ]like"
                r"|pseudo-?allerg\w*|allergie[äa]hnlich\w*|de type allergique|(?:proches?|semblables?) (?:de|[àa]) (?:celles? d.)?"
                r"une? (?:r[ée]action )?allerg\w*")
# a swollen pack, not a life jacket that inflates too slowly: the swelling word near a food container word
_PACK = (r"\b(?:emballage|barquette|bo[îi]te|conserve|couvercle|canette|cannette|bocal|bocau|sachet|opercule|capsule|pot"
         r"|brique|bouteille|flacon|poche|tube|can|tin|jar|lid|pouch|pack|dose|verpackung|deckel|lattin\w|barattol\w"
         r"|confezion\w|blik|verpakking|puszk\w|opakowa\w)(?:s|x)?\b")
_SWELL = r"(?:gonfl|bomb|swollen|swelling|bloat|aufgebl|rigonfi|hinchad|opgezwol)"
_SWOLLEN_PACK = rf"{_PACK}[^|.;¤]{{0,40}}?{_SWELL}|{_SWELL}\w*[^|.;¤]{{0,30}}?{_PACK}"
# A conservation fault is microbiological without a named germ: the food may spoil or let germs grow (fourth review:
# low salt, a broken cold chain, curdled UHT milk, a swollen pack, fermentation, a heat treatment not ensured). It comes
# after the injury terms, so a bottle that may burst stays physical, and before the packaging faults of RappelConso's
# category "défaut de fabrication, défaut d'étanchéité...", which names no cause.
CONSERVATION = (
    r"(?:manque|d[ée]faut|insuffisance|absence) de (?:sel|salage)\b|(?:faible|insuffisant|bas) (?:taux|teneur) (?:de |en )?sel\b"
    r"|(?:taux|teneur) (?:de |en )?sel (?:trop |tr[èe]s )?(?:faible|insuffisant|bas)|teneur insuffisante en sel"
    r"|insuffisamment sal[ée]|cha[îi]ne d[ue] froid|cold chain|k[üu]hlkette|catena del freddo|cadena de(?:l)? fr[íi]o"
    r"|koelketen|koudeketen|łańcuch\w* chłodnicz|kylkedja|d[ée]fauts? de conservation|mauvaise conservation"
    r"|probl[èe]mes? de conservation|lait caill[ée]|" + _SWOLLEN_PACK + "|bombage|bombiert"
    r"|fermentation|g[äa]rung|fermentazion|fermentaci[óo]n"
    r"|(?:appertisation|traitement thermique)[^|]{0,40}?(?:insuffisant|inadapt|d[ée]faillant|non (?:conforme|garanti|ma[îi]tris))"
    r"|(?:absence|d[ée]faut|manque) de (?:garantie|ma[îi]trise)[^|]{0,30}?(?:appertis|st[ée]rilis|pasteuris|traitement thermique)"
    r"|probl[èe]mes? de st[ée]rilit[ée]"
    # (sixth review) the words of the European notices for the same fault
    r"|temperature abuse|poor temperature control|temperature (?:failure|deviation)|temperaturmissbrauch")
HAZARD_RE = [
    ("microbiological", "|".join(p for _, p in PATHOGEN_RE) +
     r"|microbio|mikrobio|bact[ée]ri|bakteri|contaminants? biologiques|\bgerm(?:es|s)?\b|\bkeim|levure|yeast|\bhefe"
     r"|lievit|levadura|enterobact|coliform|toxine botul|parasit"
     # heat treatment that failed (third review, 18/12/2026: a pasteurisation fault that lets the juice ferment)
     r"|d[ée]fauts? de (?:pasteuris|st[ée]rilis)|(?:pasteurisation|st[ée]rilisation) insuffisante|insuffisamment pasteuris"
     r"|under-?pasteuri[sz]|insufficient(?:ly)? (?:pasteuri[sz]|steriliz|heat[- ]treat)"),
    ("allergen", r"allerg|alerg|allergeen"),
    ("foreign_body", r"corps [ée]trangers?|morceaux? de (?:verre|m[ée]tal|plastique|bois)|fragments? de|particules? de"
     r"|inertes|insectes?|larves?|[ée]clats? de verre|foreign (?:body|bodies|matter|material|object)"
     r"|pieces? of (?:glass|metal|plastic|wood|rubber)|(?:glass|metal|plastic|wood) (?:pieces|fragments|particles|shards)"
     r"|\binsects?\b|fremdk[öo]rper|glassplitter|glasscherben|metallteil|metallsplitter|metallstück|kunststoffteil"
     r"|kunststoffstück|plastikteil|insekt|corp[io] estrane|frammenti di|pezzi di (?:vetro|metallo|plastica)|insett"
     r"|cuerpos? extra[ñn]|fragmentos? de|trozos? de|vreemde? (?:voorwerp|deeltje|bestandd)|stukjes? (?:glas|metaal|plastic)"
     r"|glasscherf|ciał[oa] obc|corpos? estranho|främmande föremål|fremmedlegeme"),
    ("chemical", r"chimi|chemi|qu[íi]mic|pesticid|pestizid|fitosanit|phytosanit|aflatox|mycotox|mykotox|ochratox|patulin"
     r"|deoxyniv|zearal|alcalo[ïi]d|alkalo|\bdatura|atropin|scopolamin|histamin|dioxin|\bpcb|m[ée]taux lourds|heavy metal"
     r"|schwermetal|metalli pesanti|metales pesados|\bplomb\b|\blead\b|\bblei\b|cadmium|mercur|quecksilber|arsenic|arsen\b"
     r"|ethylene oxide|oxyde d.?[ée]thyl|ethylenoxid|ossido di etilene|[óo]xido de etileno|chloro[ée]thanol|chlorethanol"
     r"|substances? interdite|unauthori[sz]ed (?:substance|ingredient|novel)|nicht zugelassen|non autoris|m[ée]dicaments v[ée]t"
     r"|veterinary|tierarzneimittel|additif|additive|zusatzstoff|hydrocarbures|\bpah\b|benzo\W?a\W?pyren|acrylamid"
     r"|mineral oil|huile min[ée]rale|mineral[öo]l|biotox|toxines? (?:marines|endog)|ciguat|tetrodotox|toxin|nitrit|melamin"
     r"|sudan|cbd|cannabidiol|\bthc\b|alcool m[ée]thylique|methanol"
     # a material that releases a substance into the food (fourth review: "migration de contaminants", notice 6251)
     r"|migration|migrazion|migraci[óo]n|migratie"),
    ("physical", r"blessure|injur|verletz|lesion|lesi[óo]n|[ée]touffement|chok|ersticken|erstick|soffoc|asfixia|suffocat"
     r"|stikken|dommages internes|internal damage|projectile|explos|[ée]clatement|[ée]clater|surpression|\bburst"
     r"|sharp|scharfkantig|tagliente|cortante|coupant"),
    ("microbiological", CONSERVATION),
    ("physical", r"d[ée]faut de fabrication|(?:probl[èe]me|d[ée]faut|perte|manque)s? (?:\w+ ){0,2}d.[ée]tanch[ée]it[ée]"
     r"|non[- ][ée]tanche|leak|undicht|bomb[ée]|gonfl|swollen|bloat|aufgebl|sertissage"),
    ("labelling", r"[ée]tiquet|label(?!\s*rouge)|kennzeichn|etikett|etichett|etiquet|etiket|oznakow|traduction|translation"
     r"|[üu]bersetz|" + _DATE_WRONG)]
ALLERGEN_RE = {
    "milk": r"\blait\b|lactose|\bmilk|\bmilch|\blatte\b|\bleche\b|\bmelk\b|\bmlek[oa]|mj[öo]lk|m[æa]lk\b|\bleite\b|lapte|maito"
            r"|lactos[ée]rum|\bwhey\b|\bmolke|siero di latte|suero de leche|valleprotein|vallepulver|serwatk|\bvassle"
            # dairy products are milk (eighth review, 11915: "allergenes gluten/oeufs/produits laitiers")
            r"|produits? laitiers?|\bdairy\b|\bl[áa]cteos\b|latticini|\bzuivel|milchprodukt|mejeriprodukt|meieriprodukt"
            r"|nabia[łl]",
    "eggs": r"\b(?:œ|oe)ufs?\b|\beggs?\b|\beier?\b|\buov[oa]|\bhuevos?\b|\beieren\b|\bjaj|\bägg|\bæg\b|\bovos?\b",
    "gluten": r"gluten|\bbl[ée]\b|froment|wheat|weizen|frumento|\btrigo|tarwe|pszen|\bvete\b|hvede|\borge\b|barley|gerste"
              r"|seigle|\brye\b|roggen|avoine|\boats?\b|hafer|[ée]peautre|spelt|dinkel|\bbyg\b|cebada|\bgerst\b|j[ęe]czmie",
    "peanuts": r"arachide|cacahu|peanut|erdn[üu]ss|arachid(?!on)|\bman[íi]\b|pinda|orzesz(?:ki|ek) ziem|jordn[öø]t|amendoim",
    "nuts": r"fruits? [àa] coques?|noisette|\bnoix\b(?! de coco)|amande|pistache|cajou|tree nuts?|\bnuts?\b|hazelnut|almond"
            r"|walnut|cashew|pecan|pistachio|macadamia|schalenfr|haseln[üu]ss|\bmandel|waln[üu]ss|nocciol|mandorl"
            r"|frutta a guscio|frutos? de c[áa]scara|avellana|almendra|\bnoten\b|hazelno|amandel|orzech|migdał|n[öø]tter|n[øo]dder",
    "soybeans": r"\bsoja|\bsoy|\bsoia|\bsója",
    "sesame-seeds": r"s[ée]sam|sesam|sezam",
    "mustard": r"moutarde|mustard|\bsenf\b|senape|mostaza|mosterd|gorczyc|\bsenap|sennep|mostarda",
    "celery": r"c[ée]leri|celery|sellerie|sedano|\bapio\b|selderij|seler|selleri|\baipo\b",
    "fish": r"\bpoissons?\b|\bfish\b|\bfisch\b|\bpesce\b|pescado|\bvis\b|\bryb|\bfisk\b|\bpeixe\b",
    "crustaceans": r"crustac|krebstier|krustent|skorupiak|kr[äa]ftdjur|krebsdyr",
    "molluscs": r"mollus|weichtier|weekdier|mi[ęe]czak|bl[öø]tdjur|bl[øo]ddyr",
    "lupin": r"lupin|lupine|lupino|altramuz|łubin",
    "sulphur-dioxide-and-sulphites": r"sulfit|sulphit|sulphur dioxide|anhydride sulfureux|dioxyde de soufre|schwefel"
                                     r"|solfit|sulfiet|siarczyn|\bso2\b"}
# The families by their species too (seventh review, 9557: "orge et anchois" is gluten AND fish), to list the families
# of an allergen notice. Never to decide that a notice is about an allergen: the tuna of a histamine notice is the food,
# not an undeclared allergen (allergen_named reads the family words only). Words that mean something else in another
# corpus language are left out ("bar", "sole", "lieu", German "tun", Polish "ostra", Italian "valle").
ALLERGEN_SPECIES = {
    "fish": r"anchois|sardine|\bthon\b|saumon|maquereau|cabillaud|\bmorue|hareng|\btruite|\bmerlu|[ée]glefin"
            r"|fl[ée]tan|espadon|anguille|\bsprats?\b|tilapia|pangas|dorade|daurade|rouget|merlan|limande"
            r"|anchov|\btuna\b|salmon(?!ell)|mackerel|\bcod\b|herring|\btrout|\bhake\b|pollock|haddock|halibut|plaice"
            r"|swordfish|\beels?\b|sea ?bass|sea ?bream|whiting|sardell|anchovis|thunfisch|lachs(?!schinken)|makrele|kabeljau"
            r"|\bhering|forelle|seelachs|\bdorsch|scholle|schwertfisch|sprotte|rotbarsch|zander|acciug|\balici\b|sardin"
            r"|\btonno|salmon[ei]\b|sgombr|merluzz|\baring|\btrota|pesce spada|baccal|nasello|\borata|branzino|spigola"
            r"|anguill|anchoa|boquer[oó]n|at[uú]n\b|salm[oó]n\b|caballa|bacalao|arenque|trucha|merluza|pez espada|lubina"
            r"|ansjovis|tonijn|\bzalm|makreel|kabeljauw|\bharing|\bforel\b|koolvis|heilbot|paling|tu[ńn]czyk|[łl]oso[śs]"
            r"|\bmakrel|\bdorsz|[śs]led[źz]|pstr[ąa]g|mintaj|morszczuk|ansjos|tunfisk|\blaks|\blax\b|torsk|\bsild\b|[øo]rred"
            r"|r[øo]dsp[æa]tte|hellefisk|str[öo]mming",
    "crustaceans": r"shrimp|prawn|crevette|garnele|homard|langous|\bcrabes?\b|[ée]crevisse|\bcrabs?\b|lobster|crayfish|scampi|gamber|aragost|granchi"
                   r"|\bgambas\b|langostin|cangrej|bogavante|garna(?:al|len)|kreeft|\bkrab|krewet|homar|\brejer|hummer"
                   r"|languste|flusskrebs",
    "molluscs": r"\bmoules?\b|hu[îi]tres?|coquilles? (?:de )?(?:saint|st)[- ]jacques|calamar|\bseiches?\b|poulpe|escargot|\bbulots?\b|palourde"
                r"|p[ée]toncle|vongol|\bcozze|ostric|seppi[ae]\b|\bpolp[oi]\b|lumac|capesant|mejill[oó]n|almeja|\bpulpo"
                r"|caracol|vieira|mussel|oyster|\bclams?\b|scallop|\bsquids?\b|octopus|cuttlefish|whelk|\bsnails?\b"
                r"|muschel|\bauster|tintenfisch|\bkalmar|mossel|oester|inktvis|kokkel|ma[łl]ż|ostryg|o[śs]miornic"
                r"|musling|[øo]sters|bl[æa]ksprutte"}
# collectors may use the short SPEC names: map them to the EU 14 keys of the products (milk, soybeans, sesame-seeds...)
ALLERGEN_KEY = {"soy": "soybeans", "soya": "soybeans", "soybean": "soybeans", "sesame": "sesame-seeds",
                "sulphites": "sulphur-dioxide-and-sulphites", "sulfites": "sulphur-dioxide-and-sulphites",
                "sulphite": "sulphur-dioxide-and-sulphites", "egg": "eggs", "nut": "nuts", "tree-nuts": "nuts",
                "peanut": "peanuts", "mollusc": "molluscs", "mollusks": "molluscs", "crustacean": "crustaceans"}


def germ_text(t):
    """The text without the mentions of Bacillus cereus as the maker of a toxin (that names the toxin, not a germ)."""
    if re.search(CEREUS_NOT_FOUND, t):
        return re.sub(_CEREUS, " ", t)
    return re.sub(CEREUS_AS_MAKER, " toxin ", t)


def pathogen_in(t):
    t = germ_text(t)
    return next((k for k, p in PATHOGEN_RE if re.search(p, t)), "")


def pathogens_in(t):
    """Every germ the text names, in PATHOGEN_RE order (the first is pathogen_in's): 'listeria,salmonella'."""
    t = germ_text(t)
    return ",".join(k for k, p in PATHOGEN_RE if re.search(p, t))


def named_hazard(t):
    """The class a named agent decides, whatever the category beside it says, or "": a natural toxin (mycotoxin,
    marine biotoxin, histamine or another biogenic amine, a plant toxin, cereulide) is chemical unless a germ is named
    too (mould aside; Bacillus cereus named as the maker of the toxin is no germ). The toxin wins over a reason that
    only says "microbiologique" (notice 446: DSP toxins in the risk field, "(microbiologique)" in the reason)."""
    germs = [k for k in pathogens_in(t).split(",") if k and k != "mould"]
    if re.search(NAMED_TOXIN, t) and not germs:
        return "chemical"
    return ""


# A plant drink called milk is no milk: "lait de coco", "lait de soja", "almond milk", "Hafermilch" (eighth review,
# 9392: a coconut drink box around soy drink bricks gave milk). The word milk is put aside, the plant stays (soja is
# soy, amande a nut); nothing is said of milk being absent.
_PLANT = (r"coco|soja|soya|soia|soy|riz|rice|riso|arroz|amandes?|almonds?|mandorl[ae]|almendras?|avoine|oats?|avena"
          r"|noisettes?|hazelnuts?|nocciol[ae]|avellanas?|ch[aâ]taignes?|chanvre|hemp|quinoa|[ée]peautre|spelt|cajou"
          r"|cashews?|noix|walnuts?|kokos|coconut|cocco|pois|peas?|mandel|hafer|reis|amandel|haver|rijst|havre|ris")
PLANT_MILK = re.compile(rf"\b(?:lait|latte|leche|leite|milk|melk|milch)\s+(?:de|d['’]|di)\s*(?=(?:{_PLANT})\b)"
                        rf"|\bmleko\s+(?=(?:soj|kokos|migda|owsian|ry[żz]))"
                        rf"|\b(?P<plant>{_PLANT})[\s-]?(?:milk|milch|melk|m[æa]lk|mj[öo]lk)\b", re.I)


def allergen_text(t):
    """The text an allergen family is read in: a scallop ("noix de Saint-Jacques") is no nut, a plant drink called
    milk is no milk ("lait de soja" -> "plantdrink soja")."""
    t = re.sub(r"noix de ((?:saint|st)[- ]jacques)", r"coquille \1", t)   # a scallop, not a nut
    return PLANT_MILK.sub(lambda m: f" {m.group('plant')} plantdrink " if m.group("plant") else " plantdrink ", t)


def allergens_in(t, species=True):
    """The EU 14 families a text names, by their names or (species=True) by the species of fish, crustaceans and
    molluscs it names."""
    t = allergen_text(t)
    return ",".join(a for a in EU14 if re.search(ALLERGEN_RE[a], t)
                    or (species and a in ALLERGEN_SPECIES and re.search(ALLERGEN_SPECIES[a], t)))


# An allergen list in a reason: "hvede, byg, maelk, valleprotein og aeg", "tarwegluten en vis", "orge et anchois",
# "Almonds, Cashew Nuts, Cereals containing Gluten". Two names belong to the same list when only separators, "and" or
# "or" in one of the corpus languages and at most two words before the second name stand between them. The food that
# carries the allergen is not in the list: "sulphite in frozen shrimp", "undeclared mustard in cow's milk cream
# cheese", "soja in whey protein isolate", "MINI MANDU PRAWN ... nicht deklariertem Allergen Ei".
# "and"/"or" by language: "en" is "and" in Dutch but "in" in Spanish ("(huevo) en langostinos"), "i" is "and" in Polish
# and Catalan; English always counts (RASFF titles are in English, or bilingual)
_LIST_CONJ_EN = r"and/or|and|or|as well as|plus|&"
_LIST_CONJ = {"fr": r"et/ou|et|ou", "de": r"und/oder|und|oder|sowie|als auch", "it": r"e/o|ed|e|o|oppure",
              "es": r"y/o|y|o|e|u", "pt": r"e/ou|e|ou", "nl": r"en/of|en|of", "da": r"og/eller|og|eller",
              "no": r"og/eller|og|eller", "sv": r"och/eller|och|eller|samt", "is": r"og|eða",
              "pl": r"i/lub|i|oraz|lub|albo", "cs": r"a/nebo|a|nebo", "sk": r"a/alebo|a|alebo",
              "sl": r"in/ali|in|ali", "hr": r"i/ili|i|ili", "sr": r"i/ili|i|ili", "bs": r"i/ili|i|ili",
              "ro": r"și/sau|si/sau|și|si|sau", "hu": r"és/vagy|és|vagy", "fi": r"ja/tai|ja|tai", "lt": r"ir/ar|ir|ar",
              "el": r"και/ή|και|ή", "mk": r"и/или|и|или", "ca": r"i/o|i|o"}
# words that may stand between two names of a list ("Cashew Nuts, Cereals containing Gluten", "crevette et de
# céleri"), never a preposition: what follows "in", "on", "dans", "en"... is the food, not one more allergen
_LIST_NOT_WORD = re.compile(r"^(?:in|on|from|of|for|with|into|inside|dans|sur|en|avec|pour|im|auf|aus"
                            r"|mit|von|vom|für|nel|nella|nei|negli|su|sul|sulla|con|per|di|del|della|da|dal|op|van|met"
                            r"|voor|bij|w|we|z|ze|na|po|på|i|med|fra|från|em|no|na|com|do|da|v|ve|s|u|iz|sa|în|din|cu)$",
                            re.I)
_ALLERGEN_CUE = re.compile(r"allerg|alerg|undeclared|not declared|non[- ]?d[ée]clar|nicht (?:deklar|gekennz)|undeklar"
                           r"|non dichiarat|no declarad|niet vermeld|ikke fremg|ej deklar|niezadeklar|not mentioned"
                           r"|non mentionn|not labell?ed|non indicat|nicht angegeben", re.I)
# the label of another product: "contre-étiquette de la rillettes de limande", "labelled as salmon", "Etikett von Lachs"
_LABEL_OF = re.compile(r"(?:[ée]tiquet\w*|label(?:l?ed)?|etikett\w*|etichett\w*|etiket\w*)\s+(?:de|du|des|d'|of|for|as|von|der"
                       r"|di|del|della|van)\s*(?:la\s+|le\s+|les\s+|l'|the\s+)?(?:[^\W\d_][\w'-]*\s+){0,2}$", re.I)
_FOOD_BEFORE = re.compile(r"\b(?:in|on|dans|sur|im|nel|nella|nei|w|we|en|op|i|på|em|no|na)\s+(?:[^\W\d_][\w'-]*\s+){0,2}$",
                          re.I)
# RASFF findings: "(findings: peanut - undeclared - allergens; hazelnut - presence - allergens)"
_RASFF_FINDING = re.compile(r"(?:findings:|;)\s*([^;:()]+?)\s+-\s+[^;)]*?\ballergens\b", re.I)
# A name the notice gives as what the allergy is about (eighth review: 14783 "riz au lait ... allergiques au gluten",
# 7856 "allergisante non déclarée (lysozyme d'oeuf) et traitement du lait"): in French right after "allergiques au",
# "allergène(s)", "non déclarée (... d'", or right before "non déclaré", "(allergène", "-allergie"; in English after
# "undeclared" or before "not declared" (the English "allergy to" sentences of the FSA name every family, they stay as
# they were). When the notice names such targets, the list is theirs, the families it says may be there as traces
# ("peut contenir du gluten", "traces éventuelles d'œuf"), and the names chained to them by a plain list (separators,
# "et", "ou", an article at most); the other names are the food, its recipe or its process.
_TARGET_CUES = {
    "fr": (re.compile(r"(?:allergiques?|intol[ée]rants?)\s+(?:ou\s+(?:allergiques?|intol[ée]rants?)\s+)?"
                      r"(?:[àa]\s+(?:l['’]\s*|la\s+|les\s+)?|aux?\s+)$"
                      r"|allerg[èe]nes?\s+(?:majeurs?\s+)?(?:[:(«\"]\s*)?$"
                      r"|non[- ]d[ée]clar[ée]e?s?\s*[(:]\s*(?:[\w']+\s+){0,2}?(?:d['’]\s*|de\s+)?$", re.I),
           re.compile(r"^\s*\)?\s*non[- ](?:d[ée]clar|mentionn|[ée]tiquet|indiqu|signal)|^\s*\)?\s*\(\s*allerg"
                      r"|^[\s-]*allerg", re.I),
           re.compile(r"traces?\s+(?:[ée]ventuelles?\s+|possibles?\s+)?(?:de\s+(?:la\s+|l['’]\s*)?|d['’]\s*|du\s+|des\s+)$"
                      r"|peut\s+contenir\s+(?:des\s+traces\s+(?:de\s+|d['’]\s*))?(?:de\s+(?:la\s+|l['’]\s*)?|d['’]\s*|du\s+"
                      r"|des\s+)?$", re.I)),
    "en": (re.compile(r"\bundeclared\s+$", re.I), re.compile(r"^\s*\)?\s*not\s+declared", re.I), None)}


def _targets(t, hits, lang):
    """Families named as what the allergy is about (see _TARGET_CUES), with their traces; empty when none is."""
    cues = _TARGET_CUES.get((lang or "")[:2])
    if not cues:
        return set()
    before, after, traces = cues
    found = {a for s0, e0, a in hits if re.search(before, t[max(0, s0 - 60):s0]) or re.match(after, t[e0:e0 + 40])}
    if found and traces is not None:
        found |= {a for s0, e0, a in hits if re.search(traces, t[max(0, s0 - 60):s0])}
    return found


_LIST_ARTICLE = {"de", "d", "du", "des", "la", "le", "les", "l", "the", "der", "die", "das", "den", "het", "el", "los",
                 "las", "il", "lo", "gli"}


def _list_gap(gap, lang, strict=False):
    conj = _LIST_CONJ_EN + ("|" + _LIST_CONJ[lang] if lang in _LIST_CONJ else "")
    m = re.match(rf"^(?:\s*(?:[,;/+(:]|\)|(?<!\w)(?:{conj})(?!\w))\s*)+((?:[^\W\d_][\w'-]*\s+){{0,2}})$", gap, re.I)
    if strict and m and any(w.strip("'’") not in _LIST_ARTICLE for w in m.group(1).split()):
        return False   # "(lysozyme d'oeuf) et traitement du lait": a word of the sentence, not a list
    return bool(m) and not any(_LIST_NOT_WORD.match(w) for w in m.group(1).split())


def allergens_listed(t, known, lang=""):
    """The EU 14 families of an allergen notice's reason t: the families known (the collector's list, or the family
    names the text gives), every family named in the same list as one of them (species included), every family of a
    RASFF finding "<name> - ... - allergens"; with nothing known, the species the text names (an anchovy alone)."""
    t = allergen_text((t or "").lower())
    known = {a for a in (known if isinstance(known, (set, list, tuple)) else str(known or "").split(",")) if a in EU14}
    word_end = lambda i: i + len(re.match(r"\w*", t[i:]).group(0))   # "almond" of "almonds" ends after the s
    hits = sorted({(m.start(), word_end(m.end()), a) for a in EU14
                   for rx in (ALLERGEN_RE[a], ALLERGEN_SPECIES.get(a)) if rx for m in re.finditer(rx, t)})
    out = set(known)
    if not known:   # the names alone, in a sentence that speaks of an allergen ("substances allergisantes non déclarées |
        # nems aux crevettes ... à la place des nems au porc"), but not the food ("Undeclared allergen (albumin) in tuna
        # from Ecuador") nor the product whose label was used ("contre-étiquette de la rillettes de limande")
        out = {a for s0, e0, a in hits if not re.search(_FOOD_BEFORE, t[max(0, s0 - 40):s0])
               and not re.search(_LABEL_OF, t[max(0, s0 - 60):s0])
               and re.search(_ALLERGEN_CUE, re.split(r"[.;!?]", t[:s0])[-1] + t[s0:e0] + re.split(r"[.;!?]", t[e0:])[0])}
    else:
        # the names given as what the allergy is about, when the notice says it (eighth review)
        targets = _targets(t, hits, lang)
        if targets:
            out = targets
        grow = True
        while grow:   # a list is a chain of names: follow it both ways from every name already in
            grow = False
            for (s1, e1, a1), (s2, e2, a2) in zip(hits, hits[1:]):
                if (a1 in out) != (a2 in out) and (s2 <= e1 or _list_gap(t[e1:s2], lang, strict=bool(targets))):
                    out |= {a1, a2}
                    grow = True
    for m in _RASFF_FINDING.finditer(t):
        out |= set(filter(None, allergens_in(m.group(1)).split(",")))
    return ",".join(a for a in EU14 if a in out)


HAZARD_TEXT = {h: "|".join(p for k, p in HAZARD_RE if k == h) for h in HAZARDS if h != "other"}


def allergen_named(t):
    """The text speaks of an allergen (not of symptoms "like an allergy") and names one of the 14."""
    return bool(re.search(HAZARD_TEXT["allergen"], re.sub(ALLERGY_LIKE, " ", t)) and allergens_in(t, species=False))


def classify_hazard(text, lang="fr"):
    """(hazard, pathogen, allergen) from a notice's reason, risk or title, any of the languages above."""
    t = (text or "").lower()
    named = named_hazard(t)
    if named == "chemical" and allergen_named(t):
        named = "allergen"   # an undeclared allergen of the 14 beside the toxin: the allergen stays the hazard shown
    hazard = named or next((h for h, p in HAZARD_RE if re.search(p, t)), "other")
    return (hazard, pathogen_in(t) if hazard == "microbiological" else "",
            allergens_listed(t, allergens_in(t, species=False), lang) if hazard == "allergen" else "")


def allergen_keys(v):
    items = v if isinstance(v, list) else re.split(r"[,;|/]", str(v or ""))
    out = []
    for x in items:
        k = re.sub(r"[^a-z]+", "-", str(x).strip().lower()).strip("-")
        k = ALLERGEN_KEY.get(k, k)
        if k in EU14 and k not in out:
            out.append(k)
    return ",".join(out)


# Title of a RappelConso notice (third review, 18/12/2026): the product name comes from "libelle", the official label;
# "modeles_ou_references" only adds to it when it says something. "Nc", "néant", a weight, a number of slices or a
# packaging never name a product. When the label itself is poor ("500ml 1902"), the first reference that can name a
# product is the name. The brand stays in front, as before. Same rule as the static pages (whopakit-gen).
NAME_STOP = {"nc", "n c", "neant", "na", "n a", "nd", "n d", "non communique", "non communiquee", "non communiques",
             "non concerne", "non concernee", "sans objet", "aucun", "aucune", "inconnu", "inconnue",
             "sous atmosphere modifiee", "sous vide", "conditionne sous atmosphere modifiee", "tous", "toutes",
             "tous lots", "tous les lots", "voir photo", "voir photos", "voir ci dessous", "voir pdf", "voir fiche",
             "cf photo", "cf photos", "idem", "rien", "non applicable", "sans", "sans marque"}
_QTY_WORDS = {"environ", "env", "de", "x", "et", "a", "ou", "par", "la", "le", "les", "un", "une", "du", "des", "en",
              "g", "gr", "grs", "kg", "mg", "ml", "cl", "l", "litre", "litres", "tranche", "tranches", "piece", "pieces",
              "pot", "pots", "portion", "portions", "sachet", "sachets", "barquette", "barquettes", "boite", "boites",
              "carton", "cartons", "unite", "unites", "uvc", "colis", "poids", "variable", "fixe", "net", "format",
              "bac", "lot", "lots", "sous", "vide", "atmosphere", "modifiee", "conditionnement", "emballage", "vrac",
              "conserve", "conserves", "bocal", "bocaux", "bouteille", "bouteilles", "flacon", "flacons", "brique",
              "briques", "canette", "canettes", "tube", "tubes", "seau", "seaux",
              "ddm", "dlc", "dluo", "date", "dates", "entre", "inclus", "incluse", "incluses", "compris", "code", "barre",
              "barres", "ean", "gtin", "reference", "references", "ref", "numero",
              "gelule", "gelules", "pilulier", "piluliers", "comprime", "comprimes", "capsule", "capsules", "sac", "sacs",
              "verre", "verres", "verrine", "verrines", "protectrice", "protegee", "etui", "etuis", "conditionne",
              "conditionnee", "conditionnes", "conditionnees", "emballe", "emballee", "emballes", "emballees", "marque",
              "modele", "modeles", "seul", "pas", "tous", "toutes", "article", "articles", "expedie", "expediee",
              "expedies", "expediees", "fabrication", "fabrique", "fabriquee", "gramme", "grammes", "kilo", "kilos"}
NOBRAND_RE = r"^(sans marque|no brand|ohne marke|sin marca|senza marchio|unbranded|geen merk|bez marki|sem marca)$"


def _nkey(s):
    s = unicodedata.normalize("NFD", str(s or ""))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9+]+", " ", s).strip()


def _sp(s):
    return re.sub(r"\s+", " ", str(s or "").replace("¤", " ")).strip()


def ref_is_name(s):
    """True when a reference can name a product: not a placeholder, not only a weight, a count or a packaging."""
    k = _nkey(s)
    if not k or k in NAME_STOP:
        return False
    words = [w for w in k.split() if not re.fullmatch(r"\d+[a-z]{0,3}|[a-z]?\d+", w) and w not in _QTY_WORDS]
    return any(len(w) >= 3 for w in words)


def _words(s):
    """Words of a name that say something (no number, no quantity or packaging word), plural marks dropped."""
    return {w[:-1] if len(w) > 4 and w[-1] in "sx" else w for w in _nkey(s).split()
            if len(w) >= 3 and w not in _QTY_WORDS and not re.fullmatch(r"\d+[a-z]{0,3}|[a-z]?\d+", w)}


def rc_title(brand, label, refs):
    """'<brand> <name> (<reference> ; <reference>)' of a RappelConso notice, see the rule above."""
    b = _sp(brand)
    real_brand = b and not re.match(NOBRAND_RE, b, re.I)
    parts, seen = [], set()
    for part in str(refs or "").split("¤"):
        x = _sp(part)
        if real_brand and len(_nkey(x)) > len(_nkey(b)) + 2:   # "merguez x 6 le gaulois", ", marque carrefour"
            x = re.sub(r"(?:[\s,;]+(?:de la |de )?marque\s*:?)?\s+" + re.escape(b) + r"\s*$", "", x, flags=re.I)
        x = x.strip(" ,;-/")
        if _nkey(x) and _nkey(x) not in seen:
            seen.add(_nkey(x))
            parts.append(x)
    lab = _sp(label)
    name = lab if ref_is_name(lab) else next((x for x in parts if ref_is_name(x)), "")
    if not name:
        return " ".join(x for x in [b, _sp(refs)] if x) or lab
    if real_brand and len(_nkey(name)) > len(_nkey(b)) + 2:   # "haché de dinde 350g, volandrie" (any dash or comma before the brand)
        name = re.sub(r"[\s,;\-\u2013\u2014]+(?:de la |de )?(?:marque\s*:?\s*)?" + re.escape(b) + r"\s*$", "", name,
                      flags=re.I).strip() or name
    kn, nw = f" {_nkey(name)} ", len(_nkey(name).split())
    extras = []
    for x in parts:
        k = _nkey(x)
        if not ref_is_name(x) or f" {k} " in kn:
            continue
        w = x.split()
        if len(_nkey(" ".join(w[:nw])).split()) == nw and _nkey(" ".join(w[:nw])) == _nkey(name):
            x = " ".join(w[nw:]).strip(" ,;-/")   # "morbier aop" + "morbier aop lait cru 180g": "lait cru 180g"
            if not ref_is_name(x):
                continue
        if re.match(r"(?:ddm|dlc|dluo|lots?|code|ean|gtin|poids)\b", _nkey(x)):
            continue   # a date, a lot or a barcode identifies the batch, not the product
        if _nkey(x).replace(" ", "") in _nkey(name).replace(" ", "") or not _words(x) - _words(name) - _words(b) - set(
                ).union(*[_words(e) for e in extras]):
            continue   # a reference that only repeats the name (or an earlier reference) adds nothing
        extras.append(x)
    out = name + (" (" + " ; ".join(extras[:2]) + (" ; …" if len(extras) > 2 else "") + ")" if extras else "")
    if b and not _nkey(name).startswith(_nkey(b)):
        out = b + " " + out
    return out


def rappelconso_records(path=RAPPELCONSO):
    """RappelConso export -> common records (latest version of each notice). Extra keys keep the v8 Recall properties
    exactly: risk (risques_encourus); the title is brand + label (+ references that say something), rc_title()."""
    latest = {}
    plain = path[:-3] if path.endswith(".gz") else path   # the committed extract is gzipped; a fresh export is not
    src = gzip.open(path, "rt", encoding="utf-8") if os.path.exists(path) and path.endswith(".gz") else open(plain, encoding="utf-8")
    for r in json.load(src):
        k = r.get("numero_fiche") or r.get("id")
        if k not in latest or (r.get("numero_version") or 0) > (latest[k].get("numero_version") or 0):
            latest[k] = r
    out = []
    for r in latest.values():
        gtins, lots, bbs = [], [], []
        for ident in r.get("identification_produits") or []:
            p = (str(ident).split("$") + ["", "", "", ""])[:4]
            g = re.sub(r"\D", "", p[0])
            if len(g) >= 8:
                gtins.append(g)
            if p[1].strip() and p[1].strip() not in lots:
                lots.append(p[1].strip())
            if p[3].strip() and p[3].strip()[:10] not in bbs:
                bbs.append(p[3].strip()[:10])
        imgs = re.split(r"[\s|]+", (r.get("liens_vers_les_images") or "").strip())
        brand, model = (r.get("marque_produit") or "").strip(), (r.get("modeles_ou_references") or "").strip()
        title = rc_title(brand, r.get("libelle"), model)
        reason, risk = r.get("motif_rappel") or "", r.get("risques_encourus") or ""
        hz = classify_hazard(risk + " | " + reason)
        out.append({"id": str(r.get("id")), "country": "FR", "authority": RC_AUTHORITY, "source": "rappelconso",
                    "url": r.get("lien_vers_la_fiche_rappel") or "", "date": (r.get("date_publication") or "")[:10],
                    "lang": "fr", "title": title or r.get("libelle") or "", "title_en": "", "brand": r.get("marque_produit") or "",
                    "product": model, "category": r.get("sous_categorie_produit") or "", "gtins": gtins, "lots": lots,
                    "best_before": bbs, "health_marks": [r["marque_salubrite"]] if r.get("marque_salubrite") else [],
                    "reason": reason, "hazard": hz[0], "pathogen": hz[1], "allergen": hz[2],
                    "pathogens": pathogens_in((risk + " | " + reason).lower()) if hz[0] == "microbiological" else "",
                    "image": imgs[0] if imgs and imgs[0] else "",
                    "distributors": (r.get("distributeurs") or "").replace("¤", ", "), "countries_sold": [],
                    "licence": "Licence Ouverte / Open Licence 2.0", "risk": risk,
                    "_food": r.get("categorie_produit") == "alimentation"})
    return out


def _txt(v):
    if isinstance(v, list):
        return ", ".join(str(x).strip() for x in v if str(x).strip())
    return "" if v is None else str(v).strip()


def _lst(v):
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    return [x.strip() for x in str(v).split(",") if x.strip()] if v else []


# Sources left out of the graph entirely (records, photo links and titles): their terms forbid re-use without the
# authority's written consent.
EXCLUDED_SOURCES = {
    "at-ages": "AGES terms: all rights reserved, no re-use without written consent",
    "lu-securite-alimentaire": "public.lu terms: personal and private use only, no reproduction without written consent",
}


NO_BRAND_SOURCES = {"rasff"}   # sources whose notices never print a brand (context only, see SUMMARY-central-west.md)


def excluded_source(fn):
    """'at-ages.jsonl' or 'at-ages.links.jsonl' -> the reason it is left out, else ''."""
    return EXCLUDED_SOURCES.get(fn.split(".", 1)[0], "")


def eu_records(folder=RECALLS_EU):
    """Every <cc>-<source>.jsonl of the European collectors, cleaned to the common format. Returns (records, per-file
    stats). Lines without an id or a two-letter country are skipped and counted; a repeated id keeps its last line.
    Only the "health_marks" field is ever read as a plant code (never the free text, where company numbers, lot codes
    and postcodes look like marks). The sources of EXCLUDED_SOURCES are counted and skipped."""
    recs, stats = {}, {}
    files = sorted(f for f in os.listdir(folder) if f.endswith(".jsonl") and not f.endswith(".links.jsonl")) \
        if os.path.isdir(folder) else []
    for fn in files:
        if excluded_source(fn):
            with open(os.path.join(folder, fn), encoding="utf-8", errors="replace") as f:
                stats[fn] = collections.Counter({"excluded_reuse_terms": sum(1 for line in f if line.strip())})
            continue
        st = stats[fn] = collections.Counter()
        with open(os.path.join(folder, fn), encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                st["lines"] += 1
                try:
                    r = json.loads(line)
                except ValueError:
                    st["bad_json"] += 1
                    continue
                rid, cc = _txt(r.get("id")), _txt(r.get("country")).upper()
                cc = {"UK": "GB", "EL": "GR"}.get(cc, cc)
                if not rid or not re.match(r"^[A-Z]{2}$", cc):
                    st["no_id_or_country"] += 1
                    continue
                if rid in recs:
                    st["duplicate_id"] += 1
                title, reason, product = _txt(r.get("title")), _txt(r.get("reason")), _txt(r.get("product"))
                text = " | ".join([reason, title, product]).lower()
                hazard = _txt(r.get("hazard")).lower()
                hazard = hazard if hazard in HAZARDS else classify_hazard(text)[0]
                # a named toxin also decides over the collector's class when that class is a contaminant one or
                # finds no support in the text (an ochratoxin notice filed under mould, cereulide under labelling)
                # (fifth review: an allergen class needs an allergen, not a histamine poisoning "like an allergy")
                named = named_hazard(text)
                if named == "chemical" and hazard != "chemical" and allergen_named(text):
                    named = "allergen"
                if named and named != hazard and (hazard in ("microbiological", "chemical", "other")
                                                  or not re.search(HAZARD_TEXT[hazard], re.sub(ALLERGY_LIKE, " ", text))):
                    hazard = named
                # a conservation fault the reason states (a broken cold chain, "Kühlkettenunterbrechung") is
                # microbiological, as in France, when the collector says "other" or "chemical" with no chemical in the
                # text (sixth review: de-lmw-2643, be-afsca-6299)
                if not named and hazard in ("other", "chemical") and re.search(CONSERVATION, reason.lower()) \
                        and not (hazard == "chemical" and re.search(HAZARD_TEXT["chemical"], text)):
                    hazard = "microbiological"
                # a germ the reason names, and no allergen: the collector's allergen class came from the product's
                # name (seventh review, pl-gis-65b628fb20bd: Listeria in a cheese "made from raw cow's milk" filed as
                # milk). The milk of a cheese is its food, not an undeclared allergen.
                if hazard == "allergen" and not allergen_named(reason.lower()) and any(
                        g not in ("", "mould") for g in pathogens_in(reason.lower()).split(",")):
                    hazard = "microbiological"
                pathogen = re.sub(r"[^a-z_]+", "_", _txt(r.get("pathogen")).lower()).strip("_")
                pathogen = pathogen_in(pathogen.replace("_", " ")) or pathogen  # "e. coli", "Listeria" -> our keys
                if hazard == "microbiological" and (not pathogen or named):
                    pathogen = pathogen_in(text) or pathogen
                pathogens = ",".join(dict.fromkeys(k for k in [pathogen] + pathogens_in(text).split(",") if k)) \
                    if hazard == "microbiological" else ""
                # lots and dates as printed, without the column labels some pages repeat ("Batch Code", "Use By Date");
                # a barcode written in the lot field ("Barcode: 4061459455298") goes to the barcodes
                lots = [x for x in _lst(r.get("lots")) if re.search(r"\d", x)]
                gtins = _lst(r.get("gtins")) + [g for x in lots
                                                for g in re.findall(r"(?:barcode|ean|gtin)\D{0,5}(\d{8,14})", x, re.I)]
                allergen = allergen_keys(r.get("allergen"))
                if hazard == "allergen":
                    # every family the reason names joins the collector's list (seventh review: "tarwegluten en vis"
                    # gave gluten alone, "hvede, byg, maelk, valleprotein og aeg" too)
                    # the families listed with them in the reason (allergens_listed; the reason only: the salmon of
                    # "gerookte zalm" in a title is the food, not what is undeclared)
                    lang = _txt(r.get("lang")).lower()[:2]
                    allergen = allergens_listed(reason, allergen, lang) if allergen else (
                        allergens_listed(reason, allergens_in(text, species=False), lang)
                        if allergens_in(text, species=False) else allergens_listed(reason, "", lang))
                hm = r.get("health_marks")
                marks = _lst(hm) if isinstance(hm, list) else [_txt(hm)] if _txt(hm) else []
                # an approval number copied into the barcodes ("PL 20041601 WE" -> "20041601") is not a barcode
                mark_digits = {d for m in marks for d in re.findall(r"\d+", m) + [re.sub(r"\D", "", m)]}
                recs[rid] = {
                    "id": rid, "country": cc, "authority": _txt(r.get("authority")), "source": _txt(r.get("source")),
                    "url": _txt(r.get("url")), "date": _txt(r.get("date"))[:10], "lang": _txt(r.get("lang")).lower(),
                    "title": title or product, "title_en": _txt(r.get("title_en")), "brand": _txt(r.get("brand")),
                    "product": product, "category": _txt(r.get("category")),
                    "gtins": list(dict.fromkeys(g for g in (re.sub(r"\D", "", x) for x in gtins)
                                                if 8 <= len(g) <= 14 and g not in mark_digits)),
                    "lots": lots, "best_before": [x for x in _lst(r.get("best_before")) if re.search(r"\d", x)],
                    "health_marks": marks,
                    "reason": reason, "hazard": hazard, "pathogen": pathogen if hazard == "microbiological" else "",
                    "pathogens": pathogens,
                    "allergen": allergen if hazard == "allergen" else "", "image": _txt(r.get("image")),
                    "distributors": _txt(r.get("distributors")), "countries_sold": _lst(r.get("countries_sold")),
                    "licence": _txt(r.get("licence")), "risk": "",
                    # what the page says of the notice itself outside title and reason (the Slovenian "Ukrep", a
                    # Danish lead "Annulleres ..."): written by the collectors' add_status_text.py, read by
                    # notice_status (eighth review)
                    "status_text": _txt(r.get("status_text")), "_file": fn, "_food": True}
                st["records"] += 1
    return list(recs.values()), stats


# Status of a notice (seventh review, 19/12/2026). Some authorities publish the end of a recall as a notice of its own:
# the Italian Ministry's "Revoca" (product expired, favourable re-analysis, other reason), the Slovenian "PREKLIC
# OBVESTILA", the Dutch "ingetrokken - ...", the Norwegian "kalles ikke tilbake likevel", the Finnish "takaisinveto
# perutaan". Others rewrite the recall itself ("ANNULLERET" in Denmark, "Let op: ... ingetrokken" in the Netherlands),
# sometimes outside the title and the reason: the Slovenian measure field "Odpoklic - preklic 18.10.2024", a Danish
# lead "Annulleres, da ..." (eighth review: the limes si-uvhvvr-68ab98af1c20 stayed counted). The collectors keep that
# passage as status_text. Neither is a new recall.
# - status: '' (active), 'lifted' (lifted after a favourable re-analysis, or cancelled) or 'closed' (over, for
#   instance the product expired). A lifted notice is never counted as a recall; a closed one is (it took place).
# - A status notice of its own is tied to the recall it ends (same source, published before, same product and the
#   same lot, barcode or RASFF reference; or the same product and plant; or, with no lot printed, the same product
#   name within 60 days), which takes its status; it is then no node of its own. Not tied, it leaves the graph: it
#   would count as a recall or show a status nothing supports (its record stays in data/recall_status.json).
# - A cancelled lift is the only sure one: an Italian revocation that gives no cause is "closed" (the recall is
#   presumed real), never "lifted". A lift is tied on a lot, a barcode, a RASFF reference or a plant, never on the
#   name alone: tying it to the wrong recall would take a real recall out of the counts.
STATUS_NOTICE = re.compile(r"preklic obvestila|^\s*ingetrokken\b|(?:kalles|trekkes) ikke tilbake|takaisinve\w+ peru\w*"
                           r"|^\s*recall (?:lifted|cancell?ed)\b"
                           r"|^\s*(?:aufhebung|widerruf) (?:der|des) (?:warnung|r[üu]ckrufs)", re.I)
STATUS_IT = re.compile(r"^\s*(?:revoca\b|altro motivo di revoca)", re.I)
STATUS_IN_PLACE = re.compile(r"^\s*annulleret\b|\bannulleret[.:]|waarschuwing ingetrokken|onterechte waarschuwing"
                             r"|\s-\s*preklic\s*$", re.I)
STATUS_LIFTED = re.compile(r"favorevol|controll\w* conform|esito (?:negativo|conforme)|\bconforme\b|assente in\b"
                           r"|annullament|soggetto terzo|non (?:[èe]|era) (?:stat[ao] )?confermat|skladno|onterecht"
                           r"|ingetrokken|geen besmetting|annuller\w*|oppfyller|opphevet"
                           r"|(?:kalles|trekkes) ikke tilbake|likevel ikke|ikke været udbudt|naknadni pregled"
                           r"|ni predmet odpoklica|izpolnjuje (?:\w+ )?merila|aiheet\w*", re.I)
# the passage of status_text that ends the recall (STATUS_LIFTED then decides between lifted and closed); a Slovenian
# "preklicano" alone, with no cause, is a closure (the recall is presumed real: "odpoklic - preklicano" after a
# warning was added to the pack)
STATUS_TEXT = re.compile(r"preklic\w*|annuller\w*|tilbaketrekkingen er slettet|tilbakekallingen er slettet"
                         r"|(?:kalles|trekkes) ikke tilbake likevel|likevel ikke (?:er )?(?:trukket|kalt) tilbake"
                         r"|takaisinve\w+ peru\w*|peru\w+ takaisinve\w*|waarschuwing\w* (?:is )?ingetrokken"
                         r"|onterechte waarschuwing", re.I)
STATUS_CLOSED = re.compile(r"scadenza|scadut|superato termine|completamento (?:delle )?operazioni|ri-?etichettat"
                           r"|riconfezionat", re.I)
_STATUS_WORDS = re.compile(r"\s*[-:]?\s*\b(?:preklic obvestila|preklic|ingetrokken|annulleret"
                           r"|(?:kalles|trekkes) ikke tilbake likevel|takaisinveto perutaan)\b\s*[-:]?\s*", re.I)
_UNITS = {"gr", "g", "kg", "ml", "cl", "lt", "l", "x", "pz", "conf", "con", "per", "di", "da", "del", "della", "al", "alla",
          "in", "e", "il", "la", "le", "van", "en", "de", "het", "med", "og", "uten", "the", "and", "of"}


def _nfold(s):
    s = unicodedata.normalize("NFKD", (s or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if not unicodedata.combining(c))).strip()


def _product_words(rec):
    return {w for w in _nfold(_STATUS_WORDS.sub(" ", rec.get("title") or "")).split()
            if len(w) > 1 and w not in _UNITS and not w.isdigit()}


def _similarity(a, b):
    """Share of the product words in common (1.0 when one name holds the other); 0.5 or more: the same product."""
    if not a or not b:
        return 0.0
    return 1.0 if a <= b or b <= a else len(a & b) / len(a | b)


def _partial(rec, st):
    """True when the status passage names part of the products of the notice only: the Finnish figs and goji berries
    notice, whose page says the goji recall alone is cancelled (the figs stay recalled). Words of four letters or
    more, compared on their first five."""
    tw = {w for w in _product_words(rec) if len(w) >= 4}
    sw = {w[:5] for w in _nfold(st).split() if len(w) >= 4}
    hit = {w for w in tw if w[:5] in sw}
    return bool(hit) and hit != tw


def notice_status(rec):
    """(kind, where) of a notice: kind '', 'lifted' or 'closed'; where 'notice' (a notice of its own that ends an
    earlier recall) or 'in_place' (the recall itself, rewritten, in its title, its reason or its status_text)."""
    cat, title, reason = rec.get("category") or "", rec.get("title") or "", rec.get("reason") or ""
    text = " | ".join([cat, title, reason])
    if rec.get("source") == "salute" and STATUS_IT.search(cat):
        if re.match(r"\s*revoca per scadenza", cat, re.I):
            return "closed", "notice"
        if re.match(r"\s*revoca per analisi di revisione favorevole", cat, re.I) or STATUS_LIFTED.search(reason):
            return "lifted", "notice"
        return "closed", "notice"
    if STATUS_NOTICE.search(title):
        return ("lifted" if STATUS_LIFTED.search(text) else "closed"), "notice"
    if STATUS_IN_PLACE.search(title) or STATUS_IN_PLACE.search(reason[:160]):
        return ("lifted" if STATUS_LIFTED.search(" | ".join([text, rec.get("status_text") or ""])) else "closed"), \
            "in_place"
    st = rec.get("status_text") or ""
    if STATUS_TEXT.search(st) and not _partial(rec, st):
        return ("lifted" if STATUS_LIFTED.search(" | ".join([text, st])) else "closed"), "in_place"
    return "", ""


def _status_reason(rec, where):
    cat, reason = (rec.get("category") or "").strip(), (rec.get("reason") or "").strip()
    if where == "in_place":
        if rec.get("status_text"):   # the authority's own words on the status (eighth review)
            return _cut(rec["status_text"], STATUS_REASON_MAX)
        m = STATUS_IN_PLACE.search(rec.get("title") or "") or STATUS_IN_PLACE.search(reason[:160])
        txt = reason if STATUS_IN_PLACE.search(reason[:160]) else (rec.get("title") or "")
        return _cut(txt or (m.group(0) if m else ""), STATUS_REASON_MAX)
    if cat and reason and _nfold(cat) != _nfold(reason) and STATUS_IT.search(cat):
        return _cut(f"{cat}: {reason}", STATUS_REASON_MAX)
    return _cut(reason or cat or rec.get("title") or "", STATUS_REASON_MAX)


STATUS_REASON_MAX = 400   # the cause in full (eighth review: 160 characters cut an Italian lift on "I contr")


def _cut(s, n):
    """s cut to n characters on a word boundary, with "..." when cut."""
    s = (s or "").strip()
    return s if len(s) <= n else s[:n - 4].rsplit(" ", 1)[0].rstrip(" ,;:") + " ..."


def _status_date(rec, where):
    if where == "notice":
        return rec.get("date") or ""
    m = re.search(r"(?:opdateret|opdatering|updated|bijgewerkt|aktualisiert|posodobljeno|preklic|endret|p[äa]ivitetty)"
                  r"\D{0,12}(\d{1,2})[./-]\s?(\d{1,2})[./-]\s?(\d{4})",
                  " | ".join([rec.get("status_text") or "", rec.get("reason") or ""]), re.I)
    return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else ""


def apply_notice_status(records):
    """Give every record status, status_date, status_reason, status_url ('' when active), tie the status notices to
    the recall they end, and return (records left, log). Records left: every notice but the status notices (tied ones
    and untied ones alike). log: one line per status notice or rewritten recall, with what became of it."""
    for r in records:
        r.update(status="", status_date="", status_reason="", status_url="")
    found = [(r, *notice_status(r)) for r in records]
    notices = [(r, k) for r, k, w in found if w == "notice"]
    log = []
    for r, k, w in found:
        if w == "in_place":
            r.update(status=k, status_date=_status_date(r, w), status_reason=_status_reason(r, w), status_url=r["url"])
            log.append({"id": r["id"], "source": r["source"], "country": r["country"], "status": k, "date": r["date"],
                        "status_date": r["status_date"], "reason": r["status_reason"], "url": r["url"],
                        "outcome": "in_place", "tied_to": []})
    gone = {r["id"] for r, _ in notices}
    by_src = collections.defaultdict(list)
    for r in records:
        if r["id"] not in gone and r.get("date"):
            by_src[r["source"]].append(r)
    rasff = lambda r: set(re.findall(r"\b(20\d\d\.\d{3,5})\b", r.get("reason") or ""))
    lots = lambda r: {x for x in (re.sub(r"[^a-z0-9]", "", _nfold(v)) for v in r.get("lots") or []) if len(x) >= 3}
    marks = lambda r: {re.sub(r"[^a-z0-9]", "", _nfold(m)) for m in r.get("health_marks") or []} - {""}
    ties = collections.defaultdict(list)   # original id -> [(level, kind, notice)]
    for p, kind in notices:
        pw, pl, pm, pg, pr = _product_words(p), lots(p), marks(p), set(p.get("gtins") or []), rasff(p)
        try:
            pd = datetime.date.fromisoformat(p["date"])
        except (KeyError, ValueError):
            pd = None
        best, level = [], (0, 0.0)
        for o in by_src[p["source"]] if pd else []:
            try:
                days = (pd - datetime.date.fromisoformat(o["date"])).days
            except ValueError:
                continue
            if days < 0 or days > 1100:
                continue
            ow = _product_words(o)
            sim = _similarity(pw, ow)
            same = sim >= 0.5
            lv = 0
            if pg & set(o.get("gtins") or []) or (pr and pr & rasff(o) and (same or pl & lots(o))):
                lv = 4
            elif same and pl & lots(o):
                lv = 3
            elif same and pm and pm & marks(o) and days <= 400:
                lv = 2
            elif same and pw == ow and not pl and days <= 60:
                lv = 1
            if lv and (lv, sim) > level:   # the strongest tie, then the closest name (one pack among twelve)
                best, level = [o], (lv, sim)
            elif lv and (lv, sim) == level:
                best.append(o)
        if level[0] < (2 if kind == "lifted" else 1):
            best = []
        for o in best:
            ties[o["id"]].append((level, kind, p))
        log.append({"id": p["id"], "source": p["source"], "country": p["country"], "status": kind, "date": p["date"],
                    "status_date": p["date"], "reason": _status_reason(p, "notice"), "url": p["url"],
                    "outcome": "tied" if best else "left_out", "tied_to": sorted(o["id"] for o in best)})
    by_id = {r["id"]: r for r in records}
    for oid, lst in ties.items():
        # a lift wins over a closure (it says more); then the latest notice
        level, kind, p = max(lst, key=lambda x: (x[1] == "lifted", x[2]["date"], x[0]))
        by_id[oid].update(status=kind, status_date=p["date"], status_reason=_status_reason(p, "notice"),
                          status_url=p["url"])
    return [r for r in records if r["id"] not in gone], log


def plant_recall_ids(recalls, recalls_plant):
    """plant key -> ids of the recalls that count for it (n_recalls): a lifted recall is none (seventh review)."""
    out = collections.defaultdict(set)
    for rid, k in recalls_plant:
        if recalls[rid].get("status") != "lifted":
            out[k].add(rid)
    return out


def plant_matcher(plants):
    """Raw health mark -> graph plant codes. Exact key first; for the other European countries also the same code
    written without its inner dashes (OFF keeps the spacing of each pack: 'DE-BY-13049' and 'DE-BY13049' are one
    plant split in two nodes, both are linked). French and EMB keys stay exact (FR_RE already writes them one way)."""
    def compact(code):
        cc, _, rest = code.partition("-")
        return cc + "-" + rest.replace("-", "")
    idx = collections.defaultdict(set)
    for k in plants:
        if not k.startswith(("FR-", "EMB-")):
            idx[compact(k)].add(k)

    def match(raw):
        res = []
        for k, cc, kind in normalize_plant_code(raw):
            hits = [k] if k in plants else []
            if cc != "FR" and kind == "approved":
                hits += sorted(idx.get(compact(k), set()) - {k})
            for h in hits:
                if h not in res:
                    res.append(h)
        return res
    return match


BARE_MARK = re.compile(r"[A-Za-z]{0,3}[\s.\-]?\d{3,8}[A-Za-z]?")


def recall_node(rec):
    """Recall node properties. The v8 ones keep their v8 values for RappelConso; the v9 ones say where the notice
    comes from (country, authority, lang, source) and what it is about (hazard, pathogen, allergen). pathogens lists
    every germ the notice names, the first one being pathogen (19/12/2026)."""
    lots = ", ".join(rec["lots"])
    return {"id": rec["id"], "date": rec["date"], "title": rec["title"][:200], "reason": rec["reason"][:400],
            "risk": rec.get("risk", "")[:300], "url": rec["url"], "image": rec["image"], "brand": rec["brand"][:80],
            "category": rec["category"], "health_mark": ", ".join(rec["health_marks"])[:60],
            "distributors": rec["distributors"][:200], "country": rec["country"], "authority": rec["authority"],
            "lang": rec["lang"], "source": rec["source"], "hazard": rec["hazard"], "pathogen": rec["pathogen"],
            "pathogens": rec.get("pathogens", ""), "allergen": rec["allergen"], "gtins_n": len(set(rec["gtins"])),
            "lots": lots if len(lots) <= 120 else lots[:117].rsplit(", ", 1)[0] + " ...",
            "title_en": rec.get("title_en", "")[:200],
            # seventh review: '' (active), 'lifted' (never counted as a recall) or 'closed' (counted, it took place)
            "status": rec.get("status", ""), "status_date": rec.get("status_date", ""),
            "status_reason": rec.get("status_reason", "")[:STATUS_REASON_MAX], "status_url": rec.get("status_url", "")}


def lot_lines(rec):
    """recall_details-style lot lines of a European notice. The common format does not tie a lot to a barcode: every
    barcode gets the notice's lots, one line per best-before date as printed."""
    if not (rec["gtins"] or rec["lots"] or rec["best_before"]):
        return []
    lot = ", ".join(rec["lots"])[:120]
    dates = rec["best_before"] or [""]
    lines = [{"gtin": g, "lot": lot, "date_type": "best before" if d else "", "date": d[:10]}
             for g in (rec["gtins"] or [""]) for d in dates]
    # barcodes read on the pack photo (recalls-links): a line each, so that a scan of that barcode finds the notice
    lines += [{"gtin": g, "lot": "", "date_type": "", "date": "", "photo": True}
              for g in rec.get("_photo_gtins", []) if g not in rec["gtins"]]
    return lines[:60]


def _items(v, keys):
    """A list of strings from a list of strings or of dicts (first key found among `keys`), or one string."""
    out = []
    for x in (v if isinstance(v, list) else [v] if v else []):
        if isinstance(x, dict):
            x = next((x[k] for k in keys if x.get(k)), "")
        x = str(x or "").strip()
        if x:
            out.append(x)
    return out


def load_links(folder=RECALLS_LINKS):
    """Links read on the pack photos of the notices, by notice id: barcodes and health marks (they
    give RECALLS and AT_PLANT like the notice's own ones, the link type gets '+photo'), and likely products (a
    LIKELY_PRODUCT edge with its score and method, never a RECALLS). Missing folder or files: nothing to merge."""
    out, n = {}, collections.Counter()
    files = sorted(f for f in os.listdir(folder) if f.endswith(".links.jsonl")) if os.path.isdir(folder) else []
    for fn in files:
        if excluded_source(fn):
            n["excluded_files"] += 1
            continue
        with open(os.path.join(folder, fn), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    n["bad_json"] += 1
                    continue
                rid = str(r.get("id") or "").strip()
                if not rid:
                    continue
                e = out.setdefault(rid, {"gtins": [], "marks": [], "likely": [], "lines": 0})
                e["lines"] += 1
                e["gtins"] += [g for g in (re.sub(r"\D", "", x) for x in _items(r.get("gtins"), ("gtin", "code", "value")))
                               if 8 <= len(g) <= 14 and g not in e["gtins"]]
                e["marks"] += [m for m in _items(r.get("health_marks"), ("mark", "raw", "text", "value")) if m not in e["marks"]]
                for x in r.get("products_likely") or []:
                    if isinstance(x, dict):
                        code = re.sub(r"\D", "", str(x.get("code") or x.get("gtin") or ""))
                        sc = x.get("score")
                        e["likely"].append({"code": code, "score": float(sc) if isinstance(sc, (int, float)) else None,
                                            "method": str(x.get("method") or "")[:60]})
                    elif str(x).strip():
                        e["likely"].append({"code": re.sub(r"\D", "", str(x)), "score": None, "method": ""})
                n["lines"] += 1
    if files:
        print(f"  photo links: {len(files)} files, {n['lines']} lines, {len(out)} notices" +
              (f", {n['bad_json']} bad lines" if n["bad_json"] else ""))
    return out


def load_recalls(products, plants, countries, brand_data=None, alerts=None):
    """Recall nodes, RECALLS (barcode), AT_PLANT (health mark), ISSUED_IN and NAMES_BRAND edges from RappelConso and
    the European files. A notice enters the graph when it links to a product or a plant (the v8 rule) or, with
    brand_data (brands, families, in_family, has_brand[, made_at]), when its brand names a brand family (link = 'brand_name').
    alerts (v10 ingredient layer): {"candidates": ids}. A candidate notice that links to nothing else becomes an
    ingredient alert, NOT a Recall: alerts["nodes"][id] (Recall properties, link = 'ingredient') and
    alerts["issued_in"] (only towards countries already in the graph: an alert adds no Country node)."""
    t = time.time()
    rc = rappelconso_records()
    eu, eu_stats = eu_records()
    for fn, st in eu_stats.items():
        print(f"  recalls file {fn}: " + ", ".join(f"{k} {v}" for k, v in sorted(st.items())))
    # a lift or a closure published as a notice of its own is no recall: tied to the recall it ends, or left out
    every_id = {r["id"] for r in rc} | {r["id"] for r in eu}
    rc_ids = {r["id"] for r in rc}
    left, status_log = apply_notice_status(rc + eu)
    rc, eu = [r for r in left if r["id"] in rc_ids], [r for r in left if r["id"] not in rc_ids]
    print("  status notices: " + ", ".join(f"{k} {v}" for k, v in sorted(collections.Counter(
        f"{x['source']}/{x['status']}/{x['outcome']}" for x in status_log).items())))
    by_stripped = {c.lstrip("0"): c for c in products}
    match = plant_matcher(plants)
    names = {}
    for s, c in ISO.items():
        if c and c not in names:
            names[c] = s.replace("-", " ").title()
    recalls, recalls_prod, recalls_plant, issued_in, details_eu = {}, set(), set(), set(), {}
    alert_nodes = {}   # v10 ingredient alerts (only when alerts is given)
    per = collections.defaultdict(collections.Counter)
    bmatch = brand_matcher(brand_index(*brand_data[:4], products, made_at=brand_data[4] if len(brand_data) > 4
                                       else ())) if brand_data else None
    names_brand, fams_named = [], collections.defaultdict(set)
    links, likely = load_links(), []
    # photo-link lines whose notice id is not in the collector files (re-keyed ids, excluded sources): dropped, counted
    known = {r["id"] for r in rc} | {r["id"] for r in eu}
    for rid in [rid for rid in links if rid in every_id and rid not in known]:
        del links[rid]   # photo lines of a status notice: it is no node of its own
    unknown = [rid for rid in links if rid not in known]
    links_unknown = {"ids": len(unknown), "lines": sum(links[rid]["lines"] for rid in unknown),
                     "examples": sorted(unknown)[:10]}
    for rid in unknown:
        del links[rid]
    if unknown:
        print(f"  photo links dropped, id not in the collector files: {links_unknown['ids']} ids, "
              f"{links_unknown['lines']} lines")
    titles = {}
    try:
        titles = json.load(open(TITLES_EN, encoding="utf-8")).get("titles", {})
    except (OSError, ValueError):
        pass

    def marks_to_plants(marks, cc, have):
        res = []
        for hm in marks:
            ks = match(hm)
            if not ks and cc != "FR" and BARE_MARK.fullmatch(hm.strip()):
                ks = match(f"{cc} {hm}")  # an Irish notice printing "4008" for the mark IE 4008 EC
            res += [k for k in ks if k not in have and k not in res]
        return res
    for rec in rc + eu:
        cc = rec["country"]
        per[cc]["notices"] += 1
        gt = set()
        for g in rec["gtins"]:
            if len(g) >= 8 and g.lstrip("0") in by_stripped:
                gt.add(by_stripped[g.lstrip("0")])
        pls = marks_to_plants(rec["health_marks"], cc, [])
        # the pack photos of the notice (recalls-links): more barcodes and marks, and likely products
        ph = links.get(rec["id"])
        pgt, ppl, lik = set(), [], {}
        if ph:
            rec["_photo_gtins"] = ph["gtins"]
            pgt = {by_stripped[g.lstrip("0")] for g in ph["gtins"] if g.lstrip("0") in by_stripped} - gt
            ppl = marks_to_plants(ph["marks"], cc, pls)
            for x in ph["likely"]:
                c = by_stripped.get(x["code"].lstrip("0"))
                if c and c not in gt and c not in pgt and c not in lik:
                    lik[c] = x
        # RASFF prints no brand by design: its titles describe a hazard and an origin, never read as a brand
        named = bmatch(rec, gt | pgt, pls + ppl) if bmatch and rec.get("_food") and rec["source"] not in NO_BRAND_SOURCES else []
        if named:
            per[cc]["names_brand_notices"] += 1
            per[cc]["names_brand_edges"] += len(named)
            fams_named[cc].update(fk for fk, _, _ in named)
        if not gt and not pls and not pgt and not ppl and not named and not lik:
            if alerts is not None and rec["id"] in alerts["candidates"] and rec["id"] not in alert_nodes:
                tr = titles.get(rec["id"]) or {}
                if not rec.get("title_en") and tr.get("en") and tr.get("src") == (rec["title"] or "")[:200]:
                    rec["title_en"] = tr["en"]
                alert_nodes[rec["id"]] = dict(recall_node(rec), link="ingredient")
                per[cc]["ingredient_alerts"] += 1
            continue
        rid = rec["id"]
        tr = titles.get(rid) or {}
        if not rec.get("title_en") and tr.get("en") and tr.get("src") == (rec["title"] or "")[:200]:
            rec["title_en"] = tr["en"]
        recalls[rid] = recall_node(rec)
        kinds = (["barcode"] if gt or pgt else []) + (["health_mark"] if pls or ppl else [])
        recalls[rid]["link"] = ("+".join(kinds) if kinds else "brand_name" if named else "likely_product") + \
            ("+photo" if pgt or ppl else "")
        for fk, how, score in named:
            names_brand.append({"a": rid, "b": fk, "how": how, "score": score})
        for c, x in lik.items():
            likely.append({"a": rid, "b": c, "score": x["score"], "method": x["method"]})
        if kinds:
            per[cc]["linked"] += 1
        elif named:
            per[cc]["brand_only"] += 1
        else:
            per[cc]["likely_only"] += 1
        per[cc]["photo_recalls_edges"] += len(pgt)
        per[cc]["photo_at_plant_edges"] += len(ppl)
        per[cc]["likely_edges"] += len(lik)
        gt |= pgt
        pls += ppl
        per[cc]["recalls_edges"] += len(gt)
        per[cc]["at_plant_edges"] += len(pls)
        for c in gt:
            recalls_prod.add((rid, c))
        for k in pls:
            recalls_plant.add((rid, k))
        if cc not in countries:
            countries[cc] = {"code": cc, "name": names.get(cc) or cc}
        issued_in.add((rid, cc))
        if rec["source"] != "rappelconso":
            details_eu[rid] = {"fiche": "", "health_mark": ", ".join(rec["health_marks"])[:160], "sale_from": "",
                               "sale_to": "", "area": ", ".join(rec["countries_sold"])[:160], "country": cc,
                               "source": rec["source"], "link": recalls[rid]["link"], "lots": lot_lines(rec)}
    print(f"recalls linked: {len(recalls)} ({len(recalls_prod)} to products, {len(recalls_plant)} to plants) "
          f"from {len(rc)} RappelConso + {len(eu)} European notices in {time.time()-t:.1f}s")
    if alerts is not None:
        for rid in [r for r in alert_nodes if r in recalls]:   # an id met twice, linked the second time: a Recall
            del alert_nodes[rid]
        alerts["nodes"] = alert_nodes
        alerts["issued_in"] = sorted((rid, a["country"]) for rid, a in alert_nodes.items() if a["country"] in countries)
        alerts["by_country"] = dict(collections.Counter(a["country"] for a in alert_nodes.values()).most_common())
        alerts["candidates_linked_otherwise"] = len(alerts["candidates"] & set(recalls))
        alerts["candidates_not_in_sources"] = len(alerts["candidates"] - set(alert_nodes) - set(recalls)
                                                  - {r["id"] for r in rc} - {r["id"] for r in eu})
        print(f"ingredient alerts (notices naming an ingredient, linked to nothing else): {len(alert_nodes)} "
              f"of {len(alerts['candidates'])} candidates; ISSUED_IN {len(alerts['issued_in'])}")
    for cc in sorted(per, key=lambda c: -per[c]["notices"]):
        p = per[cc]
        print(f"  {cc}: {p['notices']} notices, {p['linked']} linked, {p['recalls_edges']} RECALLS, "
              f"{p['at_plant_edges']} AT_PLANT" + (f" | brand names: {p['names_brand_notices']} notices name "
              f"{len(fams_named[cc])} families ({p['names_brand_edges']} NAMES_BRAND), {p['brand_only']} only by brand"
                                                   if bmatch else ""))
    keys = ("notices", "linked", "recalls_edges", "at_plant_edges")
    by_cc = {cc: {k: p[k] for k in keys} for cc, p in per.items()}
    brand_stats = None
    if bmatch:
        brand_stats = {
            "edges": len(names_brand), "notices": sum(p["names_brand_notices"] for p in per.values()),
            "brand_only_notices": sum(p["brand_only"] for p in per.values()),
            "families": len(set().union(*fams_named.values())) if fams_named else 0,
            "by_how": dict(collections.Counter(e["how"] for e in names_brand)),
            "by_country": {cc: {"notices": p["notices"], "naming_a_family": p["names_brand_notices"],
                                "edges": p["names_brand_edges"], "families": len(fams_named[cc]),
                                "brand_only_notices": p["brand_only"]} for cc, p in per.items()}}
    photo_stats = {"files_notices": len(links), "recalls_edges": sum(p["photo_recalls_edges"] for p in per.values()),
                   "at_plant_edges": sum(p["photo_at_plant_edges"] for p in per.values()),
                   "likely_product_edges": len(likely),
                   "likely_only_notices": sum(p["likely_only"] for p in per.values()),
                   "dropped_unknown_id": links_unknown} if links or unknown else None
    if links:
        print(f"  photo links: {photo_stats}")
    return recalls, recalls_prod, recalls_plant, issued_in, details_eu, by_cc, (names_brand, brand_stats, likely,
                                                                                  photo_stats, status_log)


# ---------------------------------------------------------------- brand names: the weak link (A2)
# (:Recall)-[:NAMES_BRAND {how, score}]->(:BrandFamily): the notice's brand field (or its title when the brand field is
# empty) names a brand family of the graph. It says "a notice names this brand", never "this product was recalled".
NOT_A_BRAND = {"sans-marque", "sans", "marque-distributeur", "neutre", "divers", "na", "n-a", "nc", "non", "aucune",
               "aucun", "autre", "autres", "generique", "generic", "no-brand", "unbranded", "sin-marca", "ohne-marke",
               "senza-marchio", "x", "none", "inconnu", "inconnue", "vrac", "non-concerne", "marque", "brand", "marke",
               "marca", "merk", "various", "diverse", "verschiedene", "varios", "multiple", "several", "unknown",
               "bio", "organic", "fresh", "frais", "premium", "gourmet", "classic", "classique", "original", "nature",
               "naturel", "tradition", "traditionnel", "artisanal", "maison", "fermier", "ferme", "boucherie",
               "charcuterie", "fromagerie", "boulangerie", "patisserie", "epicerie", "traiteur", "poissonnerie",
               "extreme", "deluxe", "select", "selection", "excellence", "delice", "delices", "saveurs", "terroir",
               "food", "foods", "group", "groupe", "market", "supermarket", "store", "shop", "import", "export",
               "trading", "international", "europe", "plus-plus", "basic", "eco", "simple", "ready", "candy-canes"}
RETAILERS = set("""aldi lidl carrefour auchan leclerc intermarche casino monoprix systeme-u tesco sainsbury-s asda
    morrisons waitrose edeka rewe penny netto kaufland spar coop albert-heijn jumbo delhaize mercadona eroski dia
    esselunga conad billa hofer migros cora franprix leader-price match picard thiriet biocoop naturalia metro
    dunnes-stores supervalu centra marks-spencer co-op iceland farmfoods hema plus dekamarkt hoogvliet poiesz
    dirk ica salling salling-group rema-1000 kiwi meny k-market k-supermarket s-market prisma alepa biedronka zabka
    konzum dm rossmann action el-corte-ingles hipercor consum bonarea denner manor ocado costco real tegut
    les-mousquetaires geant-casino simply-market colruyt eurospin mercator tus interspar eurospar plodine studenac
    tommy ahorramas atac axfood basko bennet bofrost bonpreu condis coviran ekoplaza froiz il-gigante masymas maxidi
    promocash selex sisa sklavenitis transgourmet unes vival la-grande-epicerie-de-paris""".split())
SHORT_OWN_LABELS = {"u", "ah", "dia", "dm", "ica"}  # retailer names or own labels of 3 letters or less
COMPANY_TAIL = re.compile(r"(?:-(?:a-s|aps|as|ab|oy|oyj|ky|gmbh|ag|kg|bv|b-v|nv|n-v|sa|s-a|sas|sarl|srl|s-r-l|spa|s-p-a"
                          r"|ltd|limited|plc|inc|llc|sp-z-o-o|z-o-o|sp|d-o-o|kft|bt|zrt|s-r-o|ehf|k-s|co|cooperatief"
                          r"|u-a|ug|e-k|ohg|amba|asa|sa-nv|slu|sl|s-l|ltda|lda|oy-ab|danmark|denmark|norge|norway|suomi"
                          r"|finland|sverige|sweden|deutschland|deutchland|germany|nederland|netherlands|polska|poland"
                          r"|hrvatska|croatia|uk|ireland|france|espana|spain|italia|italy|osterreich|austria|schweiz"
                          r"|belgium|belgie|belgique|hungary|magyarorszag|europe|nordic|retail|international|group"
                          r"|gruppen|groupe|holding|foods|food|supermarkten|supermarket|supermarkets|stores|partners|nord|sud|sued"
                          r"|suisse|schweiz|hrvatska|magyarorszag|kft|cr|sk|gb|gmbh-co-kg))+$")
# "Tesco recalls ...", "Lidl ruft ... zurück", "X kaller tilbake ...": the company named before the verb is the recaller
RECALLER = re.compile(r"^(?:update\s*\(?\d*\)?\s*[-:]?\s*)?[^:]{2,80}?\s(?:recalls?|is recalling|are recalling|withdraws?"
                      r"|ruft|kaller tilbake|tilbakekaller|trekker tilbake|tilbagekalder|kalder|vert kalla|wycofuje"
                      r"|retira|richiama|roept|haalt|vont ki|stahuje)\s", re.I)
# importers written in the brand field, whose name would split into a false brand ("Nathan og Olsen", Iceland's main
# food importer, gave the family "Olsen")
IMPORTERS = re.compile(r"\bnathan\s*(?:og|&|and)\s*olsen\b", re.I)
# "sold at Tesco", "bei Aldi", "... - LIDL Hrvatska": a retailer named as the seller, cut from the product text
SELLER = re.compile(r"(?:\s[-\u2013]\s.*$|\b(?:sold|available|bought) (?:at|in|from)\b.*$|\b(?:bei|chez|hos|bij|via|i butikker"
                    r"|w sklepach|u trgovinama|magazinele|magazinul|verkauft|vendu|vendus|distribu\w+|im handel)\b.*$)", re.I)
# certification and quality labels that Open Food Facts sometimes holds as brands
LABEL_WORDS = {"demeter", "bioland", "naturland", "fairtrade", "ecocert", "rainforest-alliance", "msc", "asc", "halal",
               "kosher", "vegan", "bio-suisse", "eu-organic", "label-rouge", "igp", "aop", "aoc", "dop", "pdo", "pgi",
               "utz", "v-label", "sans-gluten", "gluten-free", "glutenfrei", "senza-glutine", "sin-gluten", "ab",
               "agriculture-biologique", "bleu-blanc-coeur", "nutri-score", "krav", "debio", "nyckelhalet", "max-havelaar"}
# common words (English and French spell-check dictionaries of the system, plus a few words of other languages that are
# also brand names in Open Food Facts): a one-word name that is a common word needs a well-known family
COMMON_WORDS = set("""scandinavian nordic european danish norwegian swedish finnish british irish polish german
    french italian spanish dutch greek baltic oriental asian american continental mediterranean kinder natur gut
    frisch vital edel feine beste welt land hof haus muhle gold sonne berg wald mein unser echt lecker zart fein
    fit leben herz liebe klasse genuss heimat ja nein campos casa sol mar vida bueno buona dolce bella vero oro
    mondo terra fresco natura sapori gusto smaak lekker goed vers huis boer zon lys sol vita""".split())


ARTICLES = set("le la les l de du des d the of a an der die das den el los las il lo i et and y und".split())


def _dictionary_words():
    words = set(COMMON_WORDS)
    for f in ("/usr/share/hunspell/en_US.dic", "/usr/share/hunspell/fr.dic"):
        try:
            with open(f, encoding="utf-8", errors="ignore") as fh:
                for line in fh:
                    w = line.split("/", 1)[0].strip()
                    if w and w[0].islower() and len(w) >= 4:
                        words.add(slug(w))
        except OSError:
            pass
    return words

# rules and scores of the link (score = share of correct matches in the hand-checked sample, see build report)
BRAND_HOW = {"brand": 1.0, "brand_alias": 0.9, "brand_company": 0.8, "brand_prefix": 0.8, "title": 0.7}
BRAND_PRECISION = ("hand check (9/12) on six fresh random samples drawn once the rules were set: 323/330 correct "
                   "(97.9 %; French 90/90, European 233/240), then 88/90 on the sources added for the final build (IT 40/40, "
                   "CZ 20/20, IS 9/10, RO 19/20); every error then fixed by a rule; score = rule strength")


def brand_index(brands, families, in_family, has_brand, products, made_at=()):
    """Names of the graph's brand families, as normalised names (slug: lower case, no accents, no punctuation) of
    family keys and names, brand keys and names, family_of aliases and the logo aliases. Also the names that are
    generic words: used in the product names of many products of OTHER families. forms: each family's names as
    written (slug), without the keys that only drop a curly apostrophe; written: the families written with an elided
    article and its apostrophe (ninth review, see brand_matcher)."""
    fam_of = dict(in_family)
    fam_prods = collections.defaultdict(set)
    prod_brands = collections.defaultdict(set)
    for c, b in has_brand:
        fam_prods[fam_of[b]].add(c)
        prod_brands[c].add(b)
    # ninth review: "loiseau" names no family written "L'oiseau"; a name is compared with the article glued only when
    # both texts write it with its apostrophe (the notice side is checked in brand_matcher)
    texts, keys = collections.defaultdict(list), collections.defaultdict(set)
    for fk, f in families.items():
        texts[fk].append(f["name"] or "")
        keys[fk].add(fk)
    for bk, b in brands.items():
        texts[fam_of[bk]] += [b["name"] or ""] + list(brand_texts(b))
        keys[fam_of[bk]].add(bk)
    forms, written = collections.defaultdict(set), set()
    for fk, ts in texts.items():
        # slug drops a curly apostrophe: "L’étal" gives "letal", a form no text writes without the apostrophe
        glued = {slug(t) for t in ts if elided_written(t) and slug(t) != plain(t)}
        forms[fk] = ({slug(t) for t in ts if not elided_written(t) or slug(t) == plain(t)} | (keys[fk] - glued)) - {""}
        if any(map(elided_written, ts)):
            written.add(fk)
    names = collections.defaultdict(set)   # name_key -> family keys (eighth review: the elided article glued)
    for fk, f in families.items():
        names[name_key(fk)].add(fk); names[name_key(f["name"])].add(fk)
    for bk, b in brands.items():
        names[name_key(bk)].add(fam_of[bk]); names[name_key(b["name"])].add(fam_of[bk])
    for a, fk in EXTRA_ALIAS.items():
        if fk in families:
            names[name_key(a)] = {fk}
            forms[fk].add(a)
    try:
        logo_alias = json.load(open(os.path.join(HERE, "static", "assets", "logos", "logos.json"))).get("aliases", {})
    except (OSError, ValueError):
        logo_alias = {}
    compact_brand = {k.replace("-", ""): k for k in brands}
    for a, v in logo_alias.items():
        fk = fam_of.get(compact_brand.get(v[2:], ""), None) if v.startswith("b:") else (v if v in families else None)
        if fk:
            names[name_key(a)] = {fk}
            forms[fk].add(slug(a))
    names.pop("", None)
    plant_fams = collections.defaultdict(set)
    for c, k in made_at:
        for b in prod_brands.get(c, ()):
            plant_fams[k].add(fam_of[b])
    # families whose brand is written with a final "+" ("Eco+"): the field "eco+" of a notice names them, though "eco"
    # alone is a common word (eighth review: eight Eco+ notices had no brand)
    plus = {fam_of[bk] for bk, b in brands.items() if re.search(r"[^\W_]\s*\+\s*$", b["name"] or "")}
    # generic words: how many products of OTHER families carry the name in their product name (1 to 4 word n-grams)
    want = set(names)
    df, df_own = collections.Counter(), collections.Counter()
    prod_fams = collections.defaultdict(set)
    for c, b in has_brand:
        prod_fams[c].add(fam_of[b])
    for c, p in products.items():
        # both forms: "jus d'orange" carries "orange" as before, "tradizioni d'italia" carries "tradizioni-ditalia"
        grams = set()
        for toks in (slug(p["name"]).split("-"), name_key(p["name"]).split("-")):
            grams |= {"-".join(toks[i:i + n]) for n in (1, 2, 3, 4) for i in range(len(toks) - n + 1)}
        grams &= want
        for g in grams:
            df[g] += 1
            for fk in names[g] & prod_fams[c]:
                df_own[(g, fk)] += 1
    return {"names": names, "size": {k: len(v) for k, v in fam_prods.items()}, "df": df, "df_own": df_own,
            "plus": plus, "forms": forms, "written": written, "prod_fams": prod_fams, "plant_fams": plant_fams}


def brand_matcher(idx):
    """Notice -> [(family key, how, score)]. Rules: normalised exact names and known aliases only, never a generic word,
    a certification label or a name of 3 letters or less (except retailer own labels), never a name shared by several
    families; retailers only when named as the brand of the product (not as the seller)."""
    names, size, df, df_own, plus = idx["names"], idx["size"], idx["df"], idx["df_own"], idx.get("plus", set())
    forms, written_fams = idx.get("forms"), idx.get("written", set())
    WORDS = _dictionary_words()  # read here, not at import: the app imports this module

    def generic(n, fk, limit):
        other = df[n] - df_own[(n, fk)]  # products of other families whose name carries n
        return other >= limit and other > df_own[(n, fk)]

    def ok_name(n, fk, limit, strict=False):
        if "-" not in n and n in WORDS and size.get(fk, 0) < (50 if strict else 20):
            return False  # "premier", "vital", "bijou": a dictionary word names a brand only for a well-known family
        if n in NOT_A_BRAND or fk in NOT_A_BRAND or n in LABEL_WORDS or fk in LABEL_WORDS:
            return False
        if all(t in NOT_A_BRAND or t in LABEL_WORDS or t in ARTICLES for t in n.split("-")):
            return False  # "bio&bio", "le traiteur": stop words only
        short = len(n.replace("-", ""))
        if short <= 3 and n not in SHORT_OWN_LABELS:
            return False
        if short == 4 and fk not in RETAILERS and size.get(fk, 0) < 10:
            return False  # "Ella" (one Dutch product) is not "Ella's Kitchen": short names need a known family
        if size.get(fk, 0) <= 2:
            limit = min(limit, 3)  # a family of one or two products: its name must not be a phrase ("le traiteur")
        return not generic(n, fk, limit)

    def resolve(n, sl=None, written=True, corr=frozenset()):
        """n: a name, the elided article glued (name_key); sl: the same name as the notice writes it (slug). The one
        family of that name, if the notice names it so: one of its names written the same (sl), or both writing the
        elided article with its apostrophe (written), or the notice's own barcodes or plants in that family (corr).
        Ninth review: "loiseau" (Fromagerie Loiseau) does not name Auchan's "L'oiseau"."""
        fks = names.get(ELISION.sub(r"\1", n))
        fk = next(iter(fks)) if fks and len(fks) == 1 else None  # a name of several families is ambiguous
        if fk is None or forms is None or sl is None:
            return fk
        return fk if sl in forms.get(fk, ()) or (written and fk in written_fams) or fk in corr else None

    def slug_prefix(sl, c):
        """The prefix of sl (slug) that is c once the elided articles are glued."""
        toks = sl.split("-")
        for j in range(1, len(toks) + 1):
            if ELISION.sub(r"\1", "-".join(toks[:j])) == c:
                return "-".join(toks[:j])
        return c

    def how(s, fk):
        return "brand" if s == name_key(fk) or name_key(FAMILY_NAMES.get(fk, "")) == s else "brand_alias"

    def from_brand(part, corr=frozenset()):
        s = name_key(part)
        if not s:
            return None
        sl, w = slug(part), elided_written(part)
        fk = resolve(s, sl, w, corr)
        if fk and fk in plus and re.search(r"[^\W_]\s*\+\s*$", part):
            # "eco+", "eco +": the brand written with its + sign, not the common word (eighth review)
            return fk, how(s, fk), s
        if fk and ok_name(s, fk, 40):
            return fk, how(s, fk), s
        fa = family_of(s)
        if fa != s and fa in size and ok_name(fa, fa, 40):
            return fa, "brand_alias", s
        s2 = COMPANY_TAIL.sub("", s)
        if s2 and s2 != s:
            fk = resolve(s2, COMPANY_TAIL.sub("", sl), w, corr) or (family_of(s2) if family_of(s2) in size else None)
            if fk and ok_name(s2, fk, 40, strict=True):
                return fk, "brand_company", s2
        toks = s.split("-")
        for i in range(len(toks) - 1, 0, -1):
            c = "-".join(toks[:i])
            fk = resolve(c, slug_prefix(sl, c), w, corr)
            if fk and name_key(fk) == c and len(c) >= 4 and size.get(fk, 0) >= 20 and ok_name(c, fk, 40, strict=True):
                return fk, "brand_prefix", c
        return None

    def product_text(rec):
        return " ".join(segments(rec))

    def segments(rec):
        """Title and product field, each cut into its parts (';'), without the recaller ('Migros ruft ... zurück')."""
        out = []
        for field in (rec["title"] or "", rec.get("product") or ""):
            for seg in re.split(r"\s*;\s*", field):
                m = RECALLER.match(seg)
                if seg.strip():
                    out.append(seg[m.end():] if m else seg)
        return out

    def own_label(n, fk):
        """'Tesco Finest', 'Carrefour le marche', 'AH': a known own label of the retailer (a brand of the graph in its
        family), not its company name ('Spar Slovenija', 'Spar Žalec', 'Lidl Northern Ireland')."""
        plain = {COMPANY_TAIL.sub("", x).replace("-", "") for x in (fk, slug(FAMILY_NAMES.get(fk, ""))) if x}
        base = COMPANY_TAIL.sub("", n).replace("-", "")
        return bool(base) and base not in plain and names.get(n) == {fk}

    def names_retailer(fk, text):
        """The retailer, or one of its own labels, is named in the product text, not as the seller ('... - LIDL
        Hrvatska', 'sold at Tesco', 'bei Aldi')."""
        t = name_key(SELLER.sub(" ", text))
        al = [n for n, fks in names.items() if fks == {fk} and (len(n) > 3 or n in SHORT_OWN_LABELS)]
        return any(re.search(r"(?:^|-)" + re.escape(n) + r"(?:-|$)", t) for n in al if n in t)

    def title_words(text):
        """Words of the product text, a hyphenated word kept whole ('Kinder-Porridge' is not the brand Kinder): (the
        word as written (slug), the word, it writes an elided article with its apostrophe (ninth review))."""
        words = []
        for m in re.finditer(r"[^\s,;:/()\[\]\"'„“”«»|+.!?]+", text):
            w = m.group()
            if slug(w):
                art = text[m.end():m.end() + 1] == "'" and re.fullmatch(r"(?i)l|d|j|qu|dell|all|nell|sull|dall", w)
                words.append((slug(w), w, bool(art) or elided_written(w)))
        return words

    def brand_like(words, i, quoted):
        """A single word names a brand at the head of the product text, in capitals ('GILLOT'), in camel case
        ('dmBio'), in quotes, or after 'Marke' / 'marque' / 'brand'."""
        w = words[i][1]
        letters = [ch for ch in w if ch.isalpha()]
        return (i == 0 or words[i][0] in quoted or (len(letters) >= 3 and all(ch.isupper() for ch in letters))
                or any(ch.isupper() for ch in w[1:]) and not all(ch.isupper() for ch in letters)
                or (i > 0 and words[i - 1][0] in ("marke", "marque", "brand", "marca", "merk", "marki", "marka", "marchio")))

    def match(rec, prods=(), plants=()):
        """prods, plants: the products and plants the notice links to by barcode or approval number; their families
        corroborate a name written without the apostrophe of its elided article."""
        out = []
        corr = set()
        for c in prods:
            corr |= idx["prod_fams"].get(c, set())
        for k in plants:
            corr |= idx["plant_fams"].get(k, set())
        text = product_text(rec)
        brand = IMPORTERS.sub(" ", rec["brand"] or "").strip(" ;,")
        if brand:
            # a "+" between two names separates them; a final "+" belongs to the name ("eco+", "eco +")
            parts = [p for p in re.split(r"\s*(?:[,;|¤]|\+(?=\s*[^\W\d_])|\s/\s|\bet\b|\band\b|\bund\b|\bog\b"
                                         r"|\by\b|\bés\b|\boraz\b)\s*", brand, flags=re.I) if p.strip()]
            if len(parts) > 1:  # the whole field first ("Marks and Spencer"), unless a retailer would hide in a list
                m = from_brand(brand, corr)
                if m and m[0] not in RETAILERS:
                    parts.insert(0, brand)
            for p in parts:
                m = from_brand(p, corr)
                if not m:
                    continue
                fk, how, n = m
                if fk in RETAILERS and rec["country"] != "FR" and not own_label(n, fk) and not names_retailer(fk, text):
                    continue  # the retailer recalls (sells) the product; it is not named as its brand
                if fk not in [x[0] for x in out]:
                    out.append((fk, how, BRAND_HOW[how]))
        elif rec["country"] != "FR":
            # title and product field read apart, so that no name is made across them ("... van Bio+" + "Bio+ ...")
            for seg in segments(rec):
                t = SELLER.sub(" ", seg)
                words = title_words(t)
                quoted = {slug(q) for q in re.findall(r"[\"„“”«»‚‘’']([^\"„“”«»‚‘’']{2,40})[\"„“”«»‚‘’']", t)}
                i = 0
                while i < len(words):
                    hit = None
                    for n_ in (4, 3, 2, 1):
                        if i + n_ > len(words):
                            continue
                        sl = "-".join(x[0] for x in words[i:i + n_])
                        g = ELISION.sub(r"\1", sl)
                        fk = resolve(g, sl, any(x[2] for x in words[i:i + n_]), corr)
                        if n_ == 1 and fk and not brand_like(words, i, quoted):
                            continue  # "uno de los campos", "Spezialnahrung für Kinder": a word of the sentence
                        if fk and len(g) >= 5 and size.get(fk, 0) >= 3 and ok_name(g, fk, 3, strict=True):
                            hit = (fk, n_)
                            break
                    if hit:
                        fk = hit[0]
                        if (fk not in RETAILERS or i == 0) and fk not in [x[0] for x in out]:
                            out.append((fk, "title", BRAND_HOW["title"]))
                        i += hit[1]
                    else:
                        i += 1
        return out
    return match


# ---------------------------------------------------------------- load
def pick_extract():
    if len(sys.argv) > 1:
        return sys.argv[1]
    return os.path.join(PREP, "off-plants-extract-v2.tsv.gz")


def load_off(src):
    """Open Food Facts extract -> products, plants, brands, families, countries and the MADE_AT, HAS_BRAND, IN_FAMILY,
    SOLD_IN edge sets."""
    t0 = time.time()
    products, plants, brands, families, countries = {}, {}, {}, {}, {}
    made_at, has_brand, in_family, sold_in = set(), set(), set(), set()
    brand_texts_seen = collections.defaultdict(set)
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
            raw = [n.strip() for n in (row.get("brands") or "").split(",") if n.strip()]
            names = {slug(n): n for n in raw}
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
                # the texts the brand is written with, apostrophe or not (ninth review: only a text that writes the
                # elided article with its apostrophe is compared with the article glued, see name_key)
                texts = brand_texts_seen[key]
                if len(texts) < 8:
                    nk = name_key(key)
                    texts.update(n for n in raw if name_key(n) == nk)
            for t in (row.get("countries_tags") or "").split(","):
                c = country_of(t.strip())
                if c:
                    countries.setdefault(c[0], {"code": c[0], "name": c[1]})
                    sold_in.add((code, c[0]))
    for key, texts in brand_texts_seen.items():
        brands[key]["texts"] = sorted(texts)
    why = {}
    merged = merge_elided_families(families, in_family, has_brand, brands, made_at, owner_groups(), why)
    MERGED_FAMILIES.clear()
    MERGED_FAMILIES.update({k: {"into": v, "why": why[k]} for k, v in merged.items()})
    print(f"parsed OFF in {time.time()-t0:.1f}s: {len(products)} products, {len(plants)} plants; "
          f"{len(merged)} brand families merged into another (elided article written two ways: "
          f"{dict(collections.Counter(why.values()))})")
    return products, plants, brands, families, countries, made_at, has_brand, in_family, sold_in


def main():
    t0 = time.time()
    src = pick_extract()
    print("extract:", src)
    products, plants, brands, families, countries, made_at, has_brand, in_family, sold_in = load_off(src)
    if LAYERS:
        print("v10 layers:", ",".join(sorted(LAYERS)))
    alerts = None
    if "ingredients" in LAYERS:
        import layer_ingredients
        alerts = {"candidates": layer_ingredients.alert_candidates()}

    # ---- recalls (RappelConso + European sources, see load_recalls)
    recalls, recalls_prod, recalls_plant, issued_in, details_eu, rec_per_country, (names_brand, brand_stats, likely,
                                                                                   photo_stats, status_log) = load_recalls(
        products, plants, countries, (brands, families, in_family, has_brand, made_at), alerts=alerts)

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
    plant_recalls = plant_recall_ids(recalls, recalls_plant)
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
        for k in rec_plants[rid] if rc.get("status") != "lifted" else ():   # a lift sends no one to check anything
            sib |= plant_prods[k]
        sib -= rec_prods[rid]
        fs = {fam_of[b] for c in sib for b in prod_brands[c]}
        cs = set().union(*(prod_countries[c] for c in sib)) if sib else set()
        rc.update(n_siblings=len(sib), n_sibling_families=len(fs), n_sibling_countries=len(cs),
                  n_recalled_products=len(rec_prods[rid]))

    merge_scores(products)
    add = merge_additives(products, made_at)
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
    if add:
        for q in ["CREATE CONSTRAINT additive_code IF NOT EXISTS FOR (n:Additive) REQUIRE n.code IS UNIQUE",
                  "CREATE CONSTRAINT source_id IF NOT EXISTS FOR (n:Source) REQUIRE n.id IS UNIQUE"]:
            db.execute(q)

    def load(cypher, rows, label):
        t = time.time()
        rows = list(rows)
        for i in range(0, len(rows), BATCH):
            db.execute(cypher, {"rows": rows[i:i + BATCH]})
        print(f"  {label}: {len(rows)} in {time.time()-t:.1f}s")

    add_set = ("" if not add else
               ", n.has_ingredients = r.has_ingredients, n.additives_n = r.additives_n, n.additive_codes = r.additive_codes, "
               "n.additive_risk_max = r.additive_risk_max, n.palm_oil = r.palm_oil, n.vegan = r.vegan, "
               "n.vegetarian = r.vegetarian, n.our_score = r.our_score, n.our_score_band = r.our_score_band, "
               "n.our_score_parts = r.our_score_parts, n.our_score_nutrition = r.our_score_nutrition, "
               "n.our_score_additives = r.our_score_additives, n.our_score_processing = r.our_score_processing")
    load("UNWIND $rows AS r MERGE (n:Product {code: r.code}) SET n.name = r.name, n.image = r.image, "
         "n.nutriscore = r.nutriscore, n.category = r.category, n.nova = r.nova, n.greenscore = r.greenscore, "
         "n.allergens = r.allergens, n.traces = r.traces, n.has_allergen_info = r.has_allergen_info" + add_set,
         products.values(), "Product")
    # official name and town of approved plants (national lists, data/plants_fr.json and plants_eu.json)
    names = {}
    for fn in ("plants_eu.json", "plants_fr.json"):
        f = os.path.join(HERE, "data", fn)
        if os.path.exists(f):
            names.update(json.load(open(f)).get("plants", {}))
    for k, pl in plants.items():
        m = names.get(k) or {}
        pl["name"], pl["town"] = m.get("name"), m.get("town")
    print("plant names:", sum(1 for pl in plants.values() if pl["name"]), "named,", sum(1 for pl in plants.values() if pl["town"]), "with a town")
    load("UNWIND $rows AS r MERGE (n:Plant {code: r.code}) SET n.country = r.country, n.kind = r.kind, n.name = r.name, n.town = r.town, "
         "n.n_products = r.n_products, n.n_brands = r.n_brands, n.n_families = r.n_families, "
         "n.n_countries = r.n_countries, n.n_recalls = r.n_recalls", plants.values(), "Plant")
    load("UNWIND $rows AS r MERGE (n:Brand {key: r.key}) SET n.name = r.name",
         [{"key": b["key"], "name": b["name"]} for b in brands.values()], "Brand")
    load("UNWIND $rows AS r MERGE (n:BrandFamily {key: r.key}) SET n.name = r.name", families.values(), "BrandFamily")
    load("UNWIND $rows AS r MERGE (n:Country {code: r.code}) SET n.name = r.name", countries.values(), "Country")
    load("UNWIND $rows AS r MERGE (n:Recall {id: r.id}) SET n.date = r.date, n.title = r.title, n.reason = r.reason, "
         "n.risk = r.risk, n.url = r.url, n.image = r.image, n.brand = r.brand, n.category = r.category, "
         "n.health_mark = r.health_mark, n.distributors = r.distributors, n.n_siblings = r.n_siblings, "
         "n.n_sibling_families = r.n_sibling_families, n.n_sibling_countries = r.n_sibling_countries, "
         "n.n_recalled_products = r.n_recalled_products, n.country = r.country, n.authority = r.authority, "
         "n.lang = r.lang, n.source = r.source, n.hazard = r.hazard, n.pathogen = r.pathogen, n.pathogens = r.pathogens, "
         "n.allergen = r.allergen, n.gtins_n = r.gtins_n, n.lots = r.lots, n.title_en = r.title_en, n.link = r.link, "
         "n.status = r.status, n.status_date = r.status_date, n.status_reason = r.status_reason, "
         "n.status_url = r.status_url", recalls.values(), "Recall")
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
    load("UNWIND $rows AS r MATCH (a:Recall {id: r.a}) MATCH (b:Country {code: r.b}) CREATE (a)-[:ISSUED_IN]->(b)",
         ({"a": a, "b": b} for a, b in issued_in), "ISSUED_IN")
    # the weak link, kept apart from RECALLS: "a notice names this brand family", never "this product was recalled"
    load("UNWIND $rows AS r MATCH (a:Recall {id: r.a}) MATCH (b:BrandFamily {key: r.b}) "
         "CREATE (a)-[:NAMES_BRAND {how: r.how, score: r.score}]->(b)", names_brand, "NAMES_BRAND")
    # read on a pack photo of the notice, not printed as a barcode or a mark: "likely this product", never RECALLS
    load("UNWIND $rows AS r MATCH (a:Recall {id: r.a}) MATCH (b:Product {code: r.b}) "
         "CREATE (a)-[:LIKELY_PRODUCT {score: r.score, method: r.method}]->(b)", likely, "LIKELY_PRODUCT")
    if add:
        load("UNWIND $rows AS r MATCH (n:Plant {code: r.code}) SET n.add_info_n = r.info, n.add_risky_n = r.risky, "
             "n.add_high_n = r.high, n.add_risky_share = r.share, n.score_n = r.score_n, n.score_avg = r.score_avg",
             add["plants"].values(), "Plant additive stats")
        load("UNWIND $rows AS r MERGE (n:Additive {code: r.code}) SET n.tag = r.tag, n.name = r.name, "
             "n.name_fr = r.name_fr, n.name_de = r.name_de, n.name_es = r.name_es, n.name_it = r.name_it, "
             "n.name_pl = r.name_pl, n.name_nl = r.name_nl, n.name_pt = r.name_pt, n.classes = r.classes, "
             "n.risk = r.risk, n.risk_rank = r.risk_rank, n.reasons = r.reasons, n.efsa_url = r.efsa_url, "
             "n.efsa_adi = r.efsa_adi, n.efsa_overexposure = r.efsa_overexposure, n.n_products = r.n_products, "
             "n.n_plants = r.n_plants", add["additives"], "Additive")
        load("UNWIND $rows AS r MERGE (n:Source {id: r.id}) SET n.title = r.title, n.year = r.year, n.url = r.url, "
             "n.kind = r.kind, n.body = r.body, n.journal = r.journal, n.doi = r.doi, n.finding = r.finding, "
             "n.verified_via = r.verified_via", add["sources"], "Source")
        load("UNWIND $rows AS r MATCH (a:Product {code: r.a}) MATCH (b:Additive {code: r.b}) CREATE (a)-[:CONTAINS]->(b)",
             ({"a": a, "b": b} for a, b in add["contains"]), "CONTAINS")
        load("UNWIND $rows AS r MATCH (a:Additive {code: r.a}) MATCH (b:Source {id: r.s}) "
             "CREATE (a)-[:EVIDENCE {role: r.role, signal: r.signal, via: r.via}]->(b)", add["evidence"], "EVIDENCE")
    # ---- v10 layers (SP_LAYERS): corporate groups, then ingredients and ingredient alerts
    layer_meta, extra_nodes, extra_rels = {}, 0, 0
    if "groups" in LAYERS:
        import layer_groups
        corp = layer_groups.add_corporate_layer(db, load, set(families), set(plants))
        extra_nodes += corp["companies"]
        extra_rels += corp["owned_by"] + corp["operated_by"] + corp["part_of"]
        layer_meta["groups"] = corp
        print("groups layer:", {k: corp[k] for k in ("companies", "owned_by", "operated_by", "part_of", "groups")})
    if "ingredients" in LAYERS:
        db.execute("CREATE CONSTRAINT alert_id IF NOT EXISTS FOR (n:Alert) REQUIRE n.id IS UNIQUE")
        # an alert has the properties of a Recall (same notice format), link = 'ingredient', and no product or plant
        load("UNWIND $rows AS r MERGE (n:Alert {id: r.id}) SET n.date = r.date, n.title = r.title, n.reason = r.reason, "
             "n.risk = r.risk, n.url = r.url, n.image = r.image, n.brand = r.brand, n.category = r.category, "
             "n.health_mark = r.health_mark, n.distributors = r.distributors, n.country = r.country, "
             "n.authority = r.authority, n.lang = r.lang, n.source = r.source, n.hazard = r.hazard, "
             "n.pathogen = r.pathogen, n.pathogens = r.pathogens, n.allergen = r.allergen, n.gtins_n = r.gtins_n, "
             "n.lots = r.lots, "
             "n.title_en = r.title_en, n.link = r.link, n.status = r.status, n.status_date = r.status_date, "
             "n.status_reason = r.status_reason, n.status_url = r.status_url", alerts["nodes"].values(), "Alert")
        load("UNWIND $rows AS r MATCH (a:Alert {id: r.a}) MATCH (b:Country {code: r.b}) CREATE (a)-[:ISSUED_IN]->(b)",
             ({"a": a, "b": b} for a, b in alerts["issued_in"]), "Alert ISSUED_IN")
        ing = layer_ingredients.load_ingredients(
            db, recall_ids=set(recalls), product_codes=set(products),
            additive_codes={a["code"] for a in add["additives"]} if add else set(), alert_ids=set(alerts["nodes"]),
            not_counted={k for k, r in recalls.items() if r.get("status") == "lifted"})
        extra_nodes += len(alerts["nodes"]) + ing["nodes"]
        extra_rels += (len(alerts["issued_in"]) + ing["is_a"] + ing["has"] + ing["concerns"] + ing["alert_concerns"]
                       + ing["additive"])
        layer_meta["ingredients"] = ing
        layer_meta["alerts"] = {
            "nodes": len(alerts["nodes"]), "issued_in": len(alerts["issued_in"]),
            "candidates": len(alerts["candidates"]), "candidates_linked_otherwise": alerts["candidates_linked_otherwise"],
            "candidates_not_in_sources": alerts["candidates_not_in_sources"], "by_country": alerts["by_country"],
            "min_conf": layer_ingredients.ALERT_MIN_CONF,
            "meaning": "an official notice that names an ingredient and links to nothing else in the graph (no barcode, "
                       "no health mark, no brand): an alert about an ingredient, never a recall of a product"}
        print("ingredient layer:", {k: ing[k] for k in ("cut", "strict", "nodes", "is_a", "has", "concerns",
                                                         "alert_concerns", "additive")})
    for q in ["CREATE INDEX plant_kind IF NOT EXISTS FOR (n:Plant) ON (n.kind)",
              "CREATE FULLTEXT INDEX product_text IF NOT EXISTS FOR (n:Product) ON EACH [n.name]",
              "CREATE FULLTEXT INDEX family_text IF NOT EXISTS FOR (n:BrandFamily) ON EACH [n.name]"]:
        try:
            db.execute(q)
        except Exception as e:
            print("index skipped:", q, e)
    n_nodes = len(products) + len(plants) + len(brands) + len(families) + len(countries) + len(recalls)
    n_rels = (len(made_at) + len(has_brand) + len(in_family) + len(sold_in) + len(recalls_prod) + len(recalls_plant)
              + len(issued_in) + len(names_brand) + len(likely))
    if add:
        n_nodes += len(add["additives"]) + len(add["sources"])
        n_rels += len(add["contains"]) + len(add["evidence"])
    n_nodes += extra_nodes
    n_rels += extra_rels
    if LAYERS:   # counts read back from the store, by label and by type, checked against the rows written
        layer_meta["nodes_by_label"] = {r["l"]: r["n"] for r in db.execute(
            "MATCH (n) RETURN labels(n)[0] AS l, count(*) AS n ORDER BY n DESC")}
        layer_meta["rels_by_type"] = {r["t"]: r["n"] for r in db.execute(
            "MATCH ()-[x]->() RETURN type(x) AS t, count(*) AS n ORDER BY n DESC")}
        got_n, got_r = sum(layer_meta["nodes_by_label"].values()), sum(layer_meta["rels_by_type"].values())
        print(f"store counts: {got_n} nodes, {got_r} relationships (rows written: {n_nodes}, {n_rels})")
        if (got_n, got_r) != (n_nodes, n_rels):
            raise SystemExit(f"count mismatch: store {got_n}/{got_r}, rows {n_nodes}/{n_rels}")
    db.close()
    size = sum(os.path.getsize(os.path.join(os.path.dirname(STORE), f)) for f in os.listdir(os.path.dirname(STORE))
               if f.startswith(os.path.basename(STORE)))
    meta = {"extract": os.path.basename(src), "nodes": n_nodes, "relationships": n_rels,
            "size_mb": round(size / 1e6, 1), "build_seconds": round(time.time() - t0, 1),
            "products": len(products), "plants": len(plants), "brands": len(brands), "families": len(families),
            "countries": len(countries),
            "recalls": sum(1 for r in recalls.values() if r["link"] not in ("brand_name", "likely_product")),  # product/plant
            "recall_nodes": len(recalls),
            "recall_titles_en": sum(1 for r in recalls.values() if r.get("title_en")),
            "photo_links": photo_stats,
            "recall_sources_excluded": EXCLUDED_SOURCES,
            "recall_countries": sorted(cc for cc, p in rec_per_country.items() if p.get("linked")),
            "recalls_by_country": rec_per_country,
            # NAMES_BRAND is NOT a recall of a product: the notice's brand field or title names the brand family
            "names_brand": dict(brand_stats or {}, meaning="the notice names this brand family; no product of the "
                                "graph is said to be recalled", precision_hand_check=BRAND_PRECISION)}
    meta["brand_families_merged"] = {
        "meaning": "brand families whose keys differ only by an elided article (l-etal-du-boucher, letal-du-boucher) "
                   "became one: why = apostrophe (both written with it in Open Food Facts), barcode (a product carries "
                   "both), plant (a plant makes products of both) or group (one owner group)",
        "by_why": dict(collections.Counter(v["why"] for v in MERGED_FAMILIES.values())),
        "families": dict(sorted(MERGED_FAMILIES.items()))}
    in_graph = set(recalls) | set((alerts or {}).get("nodes") or {})
    by_status = collections.Counter((x["source"], x["status"], x["outcome"]) for x in status_log)
    meta["notice_status"] = {
        "meaning": "a lift or a closure published as a notice of its own is tied to the recall it ends (which takes "
                   "status lifted or closed) or left out of the graph; a recall rewritten as cancelled is lifted in "
                   "place; a lifted recall is never counted, a closed one is (data/recall_status.json)",
        "by_source": {f"{a}/{b}/{c}": n for (a, b, c), n in sorted(by_status.items())},
        "recalls_lifted": sum(1 for r in recalls.values() if r.get("status") == "lifted"),
        "recalls_closed": sum(1 for r in recalls.values() if r.get("status") == "closed")}
    json.dump({"meta": {"what": "Notices that end a recall (lifted after a favourable re-analysis or cancelled; closed, "
                                "for instance the product expired), as the authorities publish them, and what the "
                                "build made of each: tied (to the recall it ends, listed in tied_to, which takes the "
                                "status), left_out (no recall found: not in the graph), in_place (the recall itself "
                                "rewritten as cancelled). in_graph: the tied recalls or the rewritten notice are nodes.",
                        "counts": meta["notice_status"]["by_source"]},
               "notices": [dict(x, in_graph=sorted(i for i in (x["tied_to"] or [x["id"]] if x["outcome"] != "left_out"
                                                               else []) if i in in_graph))
                           for x in sorted(status_log, key=lambda x: (x["source"], x["date"], x["id"]))]},
              open(STATUS_OUT, "w"), ensure_ascii=False, indent=1)
    print(f"{STATUS_OUT}: {len(status_log)} status notices; recalls lifted {meta['notice_status']['recalls_lifted']}, "
          f"closed {meta['notice_status']['recalls_closed']}")
    if details_eu or os.environ.get("SP_DETAILS_EU_OUT"):
        json.dump(details_eu, open(DETAILS_EU, "w"), ensure_ascii=False, separators=(",", ":"))
        print(f"{DETAILS_EU}: {len(details_eu)} European notices, {sum(len(v['lots']) for v in details_eu.values())} lot lines")
    else:
        print(f"no European recall files in {RECALLS_EU}: French notices only, {DETAILS_EU} left as it is")
    if add:
        meta.update(additives=len(add["additives"]), sources=len(add["sources"]), contains=len(add["contains"]),
                    evidence=len(add["evidence"]), products_with_ingredients=sum(1 for p in products.values() if p["has_ingredients"]),
                    products_scored=add["n_scored"])
    if LAYERS:
        meta["layers"] = sorted(LAYERS)
        meta.update(layer_meta)
    json.dump(meta, open(META, "w"), indent=1)
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
