"""Corporate groups layer of the Whopakit build (v10): Company nodes and the OWNED_BY, OPERATED_BY, PART_OF edges.

    (:BrandFamily)-[:OWNED_BY {source, confidence, kind}]->(:Company {id, name, country, wikidata, siren, group_id, ...})
    (:Plant)-[:OPERATED_BY {source, confidence, kind}]->(:Company)
    (:Company)-[:PART_OF {source, confidence, kind}]->(:Company)       subsidiary -> parent, up to the group
kind = 'register' (read in an official list, a company register, a Wikidata property or the Open Food Facts owner
field) or 'name_match' (matched by name: "brand named like the operator of plant X"). Strict figures (the rings of a
recall) follow the 'register' links only.

Called by build.py main() when SP_LAYERS holds "groups" (see build.py). Same code and data as the layer measured on
9 December 2026, plus two guards and a count by source kind:
- legal entities only: a company whose name looks like a person (norm.is_person_like, the rule the data was made
  with) is dropped, and so are the farm holdings (EARL, GAEC, SCEA, SCL, GFA): their names often carry a family name
  ("EARL <surname> - <farm>"). SP_GROUPS_FARMS=1 keeps the farm holdings;
- SP_GROUPS_STRICT=1 keeps only the links read in a register or a database (official lists, company register,
  Wikidata properties, Open Food Facts owner field) and drops the ones matched by name ("brand named like the operator
  of plant X", "operator name starts with the group name"). Off by default: the layer was measured with them
  (OWNED_BY 59/60 correct on a random sample).
Data: companies.jsonl, owned_by.jsonl, operated_by.jsonl, part_of.jsonl in SP_CORPORATE (default below).
The PART_OF links read in the French company register (legal-entity president of a SAS) are kept: only legal
entities are read and stored there, never a person.
"""
import collections, hashlib, json, os, re, sys, unicodedata

# the extracts are not in this repository (the release file already holds the layer): SP_CORPORATE names their folder
DATA = os.environ.get("SP_CORPORATE") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "raw", "corporate")
STRICT = os.environ.get("SP_GROUPS_STRICT", "") == "1"
KEEP_FARMS = os.environ.get("SP_GROUPS_FARMS", "") == "1"
FARM_FORMS = {"EARL", "GAEC", "SCEA", "SCL", "GFA"}
# links matched by name rather than read in a register or a database (left out with SP_GROUPS_STRICT=1)
NAME_MATCH = re.compile(r"named like|carries the brand name|starts with the group name", re.I)


def _read(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _sha(name):
    with open(os.path.join(DATA, name), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:16]


def _person_like():
    """The person-name rule the corporate data was made with (norm.py, in SP_CORPORATE_SCRIPTS), read-only. Falls back
    to a rule that never matches when that script is not there (this repository)."""
    try:
        sys.path.insert(0, os.environ.get("SP_CORPORATE_SCRIPTS") or os.path.join(os.path.dirname(DATA), "scripts"))
        import norm
        return norm.is_person_like
    except Exception:
        return lambda name: False


def _fold(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().upper()
    return re.findall(r"[A-Z]+", s)


def _is_farm(name):
    t = _fold(name)
    return bool(t) and t[0] in FARM_FORMS


def _kind(source):
    return "name_match" if NAME_MATCH.search(source or "") else "register"


def _groups(companies, part_of):
    """Root of each company's PART_OF chain (its group), with the chain depth. Cycles are impossible in the files
    (broken at export), the guard is only a safety net."""
    parent = {r["company"]: r["parent"] for r in part_of}
    out = {}
    for cid in companies:
        cur, seen = cid, [cid]
        while cur in parent and parent[cur] not in seen and len(seen) < 16:
            cur = parent[cur]
            seen.append(cur)
        out[cid] = (cur, len(seen) - 1)
    return out


def read_rows(family_keys=None, plant_codes=None):
    """Plain-Python rows of the layer, filtered to the families and plants of this build. Returns (rows, stats)."""
    person_like = _person_like()
    companies = {r["id"]: r for r in _read("companies.jsonl")}
    dropped = collections.Counter()
    for cid in list(companies):
        n = companies[cid].get("name") or ""
        if person_like(n):
            dropped["person_like"] += 1
            del companies[cid]
        elif not KEEP_FARMS and _is_farm(n):
            dropped["farm_holding"] += 1
            del companies[cid]
    owned = [r for r in _read("owned_by.jsonl") if r["company"] in companies
             and (family_keys is None or r["family"] in family_keys)]
    operated = [r for r in _read("operated_by.jsonl") if r["company"] in companies
                and (plant_codes is None or r["plant"] in plant_codes)]
    part_of = [r for r in _read("part_of.jsonl") if r["company"] in companies and r["parent"] in companies]
    if STRICT:
        n0 = len(owned) + len(operated) + len(part_of)
        owned = [r for r in owned if _kind(r["source"]) != "name_match"]
        operated = [r for r in operated if _kind(r["source"]) != "name_match"]
        part_of = [r for r in part_of if _kind(r["source"]) != "name_match"]
        dropped["name_match_links"] = n0 - len(owned) - len(operated) - len(part_of)
    # keep only companies reached from this build (an owner, an operator, or one of their ancestors)
    parent = {r["company"]: r["parent"] for r in part_of}
    keep = {r["company"] for r in owned} | {r["company"] for r in operated}
    for cid in list(keep):
        cur, n = cid, 0
        while cur in parent and n < 16:
            cur = parent[cur]
            keep.add(cur)
            n += 1
    companies = {k: v for k, v in companies.items() if k in keep}
    part_of = [r for r in part_of if r["company"] in keep]
    grp = _groups(companies, part_of)
    n_plants = collections.Counter(r["company"] for r in operated)
    n_fams = collections.Counter(r["company"] for r in owned)
    g_plants, g_fams, g_members = collections.Counter(), collections.Counter(), collections.Counter()
    for cid in companies:
        g = grp[cid][0]
        g_plants[g] += n_plants[cid]
        g_fams[g] += n_fams[cid]
        g_members[g] += 1
    rows = []
    for cid, c in companies.items():
        g, depth = grp[cid]
        rows.append({"id": cid, "name": c["name"], "country": c.get("country"), "wikidata": c.get("wikidata"),
                     "siren": c.get("siren"), "group_id": g, "group_name": companies[g]["name"], "depth": depth,
                     "n_plants": n_plants[cid], "n_families": n_fams[cid],
                     "is_group": cid == g and g_members[g] > 1,
                     "group_plants": g_plants[g], "group_families": g_fams[g], "group_members": g_members[g]})
    stats = {"dropped": dict(dropped), "strict": STRICT, "farm_holdings_kept": KEEP_FARMS,
             "by_source_kind": {k: dict(collections.Counter(_kind(r["source"]) for r in v))
                                for k, v in (("owned_by", owned), ("operated_by", operated), ("part_of", part_of))},
             "data": {f: _sha(f) for f in ("companies.jsonl", "owned_by.jsonl", "operated_by.jsonl", "part_of.jsonl")},
             "data_folder": os.path.basename(os.path.normpath(DATA))}  # no host path in the published meta
    for r in owned + operated + part_of:
        r["kind"] = _kind(r["source"])
    return {"companies": rows, "owned": owned, "operated": operated, "part_of": part_of}, stats


def add_corporate_layer(db, load, family_keys=None, plant_codes=None):
    """Write the layer into the build's open connection. `load` is build.py's load(cypher, rows, label)."""
    rows, stats = read_rows(family_keys, plant_codes)
    db.execute("CREATE CONSTRAINT company_id IF NOT EXISTS FOR (n:Company) REQUIRE n.id IS UNIQUE")
    load("UNWIND $rows AS r MERGE (n:Company {id: r.id}) SET n.name = r.name, n.country = r.country, "
         "n.wikidata = r.wikidata, n.siren = r.siren, n.group_id = r.group_id, n.group_name = r.group_name, "
         "n.depth = r.depth, n.n_plants = r.n_plants, n.n_families = r.n_families, n.is_group = r.is_group, "
         "n.group_plants = r.group_plants, n.group_families = r.group_families, n.group_members = r.group_members",
         rows["companies"], "Company")
    load("UNWIND $rows AS r MATCH (a:Company {id: r.company}) MATCH (b:Company {id: r.parent}) "
         "CREATE (a)-[:PART_OF {source: r.source, confidence: r.confidence, kind: r.kind}]->(b)", rows["part_of"], "PART_OF")
    load("UNWIND $rows AS r MATCH (a:BrandFamily {key: r.family}) MATCH (b:Company {id: r.company}) "
         "CREATE (a)-[:OWNED_BY {source: r.source, confidence: r.confidence, kind: r.kind}]->(b)", rows["owned"], "OWNED_BY")
    load("UNWIND $rows AS r MATCH (a:Plant {code: r.plant}) MATCH (b:Company {id: r.company}) "
         "CREATE (a)-[:OPERATED_BY {source: r.source, confidence: r.confidence, kind: r.kind}]->(b)", rows["operated"], "OPERATED_BY")
    try:
        db.execute("CREATE FULLTEXT INDEX company_text IF NOT EXISTS FOR (n:Company) ON EACH [n.name]")
        db.execute("CREATE INDEX company_group IF NOT EXISTS FOR (n:Company) ON (n.group_id)")
    except Exception as e:
        print("company index skipped:", e)
    out = {"companies": len(rows["companies"]), "owned_by": len(rows["owned"]), "operated_by": len(rows["operated"]),
           "part_of": len(rows["part_of"]), "groups": sum(1 for r in rows["companies"] if r["is_group"])}
    out.update(stats)
    return out
