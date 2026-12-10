# Architecture: one Relate file, every surface

Back to the [README](../README.md). The Relate features, one by one with timings, are in [RELATE.md](RELATE.md). The schema figure below predates the group and ingredient layers (7,266 companies, 1,296 ingredients, 8,067 ingredient alerts); the tables list them, and every count is in [NUMBERS.md](NUMBERS.md).

## In short

- **One Relate file.** The whole graph (products, plants, brands, countries, recalls, additives and their sources, companies, ingredients) is one embedded [Relate](https://relatedb.ai) store, `store/sameplant.rl`. The web app, the JSON API, the Relate CLI, the tests and two MCP servers all read that same file. [Why a single file](#the-graph).
- **One path at the core.** `(:Recall)-[:AT_PLANT]->(:Plant)<-[:MADE_AT]-(:Product)<-[:RECALLS]-(:Recall)`, then brands, countries, dates, allergens and additives around it. Every API answer returns the Cypher it ran, and the app prints it under each view.
- **Checked, not claimed.** `scripts/verify.py` re-runs the Morbier story with Cypher; 136 tests run in CI on a committed slice of the graph; an independent recount in plain Python, without Relate, agrees with the Cypher on every French recall that names a plant; the three rings are backtested on years of official notices ([BACKTESTS.md](BACKTESTS.md)); a daily job compares new official notices with the graph. Each check, with its command and expected output: [JUDGES.md](JUDGES.md).
- **Open and official data only.** Open Food Facts (ODbL), the French recall notices of RappelConso (Licence Ouverte), the public notices of 23 other European food safety authorities, each under its own terms ([EUROPE.md](EUROPE.md)), and national lists of approved plants. No account, no key, nothing to install to try it.

## The graph

<picture>
  <source media="(max-width: 700px) and (prefers-color-scheme: dark)" srcset="graph-schema-compact-dark.svg">
  <source media="(max-width: 700px)" srcset="graph-schema-compact.svg">
  <source media="(prefers-color-scheme: dark)" srcset="graph-schema-dark.svg">
  <img src="graph-schema.svg" alt="Whopakit's graph schema, read from the store. Plant sits at the centre. A Recall points to its Plant (AT_PLANT), to the Products it names (RECALLS), to the Country that issued it (ISSUED_IN), to the BrandFamily it names (NAMES_BRAND) and to a likely Product (LIKELY_PRODUCT); a Product points to its Plant (MADE_AT), its Brand (HAS_BRAND), which belongs to a BrandFamily (IN_FAMILY), the Countries where it is sold (SOLD_IN) and its Additives (CONTAINS), each backed by Sources (EVIDENCE). The core walk, recall to plant to the plant's other products to their own recalls, and the scan path, product to brand to brand family, are highlighted. Every label shows its node count and key properties, every arrow its relationship count, as counted in the store.">
</picture>
<p align="center"><sub>Drawn from the store itself: <code>python scripts/schema_figure.py store/sameplant.rl</code> rewrites the four SVGs in <code>docs/</code> (light, dark, and a narrow version for phones). This figure was drawn before the group and ingredient layers.</sub></p>

**Mode: single file.** The whole graph is one Relate store, `store/sameplant.rl` (about 128 MB, opened in-process by the `relate` Python package). It is not committed (too big for git): get it with `./scripts/fetch_store.sh` (a [release asset](https://github.com/MisterBD/whopakit/releases), sha256 checked) or rebuild its French part from the committed extracts with `python build.py`; with `SP_LAYERS=groups,ingredients`, the same command adds the group and ingredient layers from their own extracts (11 minutes on our shared server). A 496 KB cut of it, [examples/morbier.rl](../examples/morbier.rl) (the story's plant, its 142 products, 35 recalls from 7 countries), is committed and is what CI and the tests run on.

**Why a single file, and not a server.**

- **Portable.** The graph is a file you can copy, attach to an investigation, version as a release, or hand to a colleague. No database to install or keep running.
- **Inspectable.** `relate --database examples/morbier.rl --read-only "MATCH ..."` answers from the shell; the same file opens in the app, the tests and an MCP client.
- **Offline and fast.** The app opens it in-process: no network hop, queries in milliseconds, nothing to secure but a read-only file.
- **One file, every surface.** The web app (Python, embedded), the Relate CLI (the agent's `read_cypher`), Relate's MCP server (`relate serve --mcp --read-only`) and the test suite all read the same bytes. What you check is what the app serves.

**The data model** ([agent_schema.json](../agent_schema.json) is the version the agent reads; counts are in [The data, in numbers](NUMBERS.md#the-data-in-numbers)):

| Node | What it is | Key properties |
|---|---|---|
| `Product` | a food product from Open Food Facts | `code` (barcode), `name`, `nutriscore`, `nova`, `greenscore`, `allergens`, `traces`, `additive_codes`, `our_score` |
| `Plant` | an EU approved plant (health mark) or a French packager code | `code` (for example `FR-25-155-001`), `country`, `kind` (approved or packager), `name`, `town`, `n_products`, `n_recalls` |
| `Brand`, `BrandFamily` | brands, with own labels grouped under their retailer | `key`, `name` |
| `Country` | where a product is sold | `code`, `name` |
| `Recall` | an official recall notice: RappelConso (France) or another European food safety authority | `id`, `date`, `title`, `title_en`, `reason`, `health_mark` (as printed), `url` (official notice), `country`, `authority`, `link` (how it reaches the graph), `hazard` |
| `Additive`, `Source` | an E-number, and the studies or rulings behind its risk level | E-number, risk level and reasons; source title, year, DOI or URL, finding |
| `Company` | a company that operates a plant, owns a brand or owns another company (companies only, no person) | `id` (`fr:` and the SIREN for a French company), `name`, `siren`, `wikidata`, `group_id`, `group_name` |
| `Ingredient` | an ingredient of the Open Food Facts taxonomy | `id` (for example `en:cayenne-pepper`), `name`, `name_fr`, `allergen`, `e_number` |
| `Alert` | an official notice that names an ingredient and no product (mostly RASFF): never a product recall | `id`, `date`, `title`, `title_en`, `url`, `country`, `authority`, `link` (always `ingredient`) |

| Relationship | Meaning |
|---|---|
| `(:Product)-[:MADE_AT]->(:Plant)` | health mark or packager code on the pack (Open Food Facts) |
| `(:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(:BrandFamily)` | brands, own labels under their retailer |
| `(:Product)-[:SOLD_IN]->(:Country)` | countries where the product is sold |
| `(:Recall)-[:AT_PLANT]->(:Plant)` | health mark printed in the notice |
| `(:Recall)-[:RECALLS]->(:Product)` | barcode in the notice |
| `(:Recall)-[:ISSUED_IN]->(:Country)` | the country whose authority published the notice |
| `(:Recall)-[:NAMES_BRAND {how, score}]->(:BrandFamily)` | the notice names this brand family (no product is said to be recalled) |
| `(:Recall)-[:LIKELY_PRODUCT {score, method}]->(:Product)` | a name match with the notice, a lead to check, never a recall |
| `(:Product)-[:CONTAINS]->(:Additive)-[:EVIDENCE]->(:Source)` | additives, and the sources behind each risk level |
| `(:Plant)-[:OPERATED_BY]->(:Company)` | the operator, from the official lists of approved plants |
| `(:BrandFamily)-[:OWNED_BY]->(:Company)`, `(:Company)-[:PART_OF]->(:Company)` | brand owners and parent companies, from the French company register, Wikidata and the Open Food Facts `owner` field (`kind = 'register'`); links found by name similarity are kept apart (`kind = 'name_match'`) and out of the headline numbers |
| `(:Product)-[:HAS_INGREDIENT]->(:Ingredient)-[:IS_A]->(:Ingredient)` | ingredient lists and the taxonomy (no cycle) |
| `(:Recall)-[:CONCERNS_INGREDIENT]->(:Ingredient)`, `(:Alert)-[:CONCERNS_INGREDIENT]->(:Ingredient)` | the notice's own text names the ingredient (nothing inferred) |
| `(:AgentRun)-[:RAN]->(:AgentQuery)`, `(:AgentRun)-[:ABOUT]->(...)` | the agent's memory, written back after each run |

**Three real queries from [app.py](../app.py).** Every data route is one or a few Cypher queries, and every answer returns them (`queries`: Cypher, parameters, milliseconds, rows); the interface prints them under each view.

Sister products of a recall, split by the dates of their own notices (`/api/recall/{id}`; `$asof` and `$country` are the two filters, `null` means none):

```cypher
MATCH (r:Recall {id: $id})-[:AT_PLANT]->(:Plant)<-[:MADE_AT]-(other:Product)
WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(other) }
  AND ($country IS NULL OR EXISTS { MATCH (other)-[:SOLD_IN]->(c:Country) WHERE c.name = $country OR c.code = $country })
WITH DISTINCT r, other
OPTIONAL MATCH (other)<-[:RECALLS]-(r2:Recall)
WHERE r2.id <> r.id AND ($asof IS NULL OR r2.date <= $asof)
WITH r, other, collect(r2.date) AS ds
RETURN count(other) AS total,
       sum(CASE WHEN size(ds) > 0 THEN 1 ELSE 0 END) AS with_own,
       sum(CASE WHEN any(x IN ds WHERE x <= r.date) THEN 1 ELSE 0 END) AS before,
       sum(CASE WHEN size(ds) > 0 AND all(x IN ds WHERE x > r.date) THEN 1 ELSE 0 END) AS later
```

From a scanned barcode to its sister products, each with its brands and its own number of recalls (`/api/product/{barcode}`):

```cypher
MATCH (p:Product {code: $code})-[:MADE_AT]->(pl:Plant)<-[:MADE_AT]-(o:Product)
WHERE o.code <> $code
WITH DISTINCT o, pl
OPTIONAL MATCH (o)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
OPTIONAL MATCH (o)<-[:RECALLS]-(r:Recall)
WITH o, pl, collect(DISTINCT f.name) AS brands, count(DISTINCT r) AS recalls
RETURN o.code AS code, o.name AS name, o.image AS image, o.nutriscore AS nutriscore, o.nova AS nova,
       o.greenscore AS greenscore, brands, recalls, pl.code AS plant
ORDER BY recalls DESC, CASE WHEN o.image = '' THEN 1 ELSE 0 END, size(brands) DESC LIMIT 24
```

For an undeclared-allergen recall, the other products of the plant that already list one of the allergens named in the notice (`$found`, read from the French text, for example `["eggs", "mustard"]`):

```cypher
MATCH (r:Recall {id: $id})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(p:Product)
WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(p) } AND p.has_allergen_info
  AND any(a IN $found WHERE a IN p.allergens OR a IN p.traces)
OPTIONAL MATCH (p)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
WITH pl, p, collect(DISTINCT f.name) AS brands
RETURN pl.code AS plant, p.code AS code, p.name AS name, p.image AS image, brands,
       [a IN $found WHERE a IN p.allergens] AS contains, [a IN $found WHERE a IN p.traces] AS traces
ORDER BY size(contains) DESC, CASE WHEN p.image = '' THEN 1 ELSE 0 END LIMIT 60
```

**Relate features used:** the embedded Python client (`relate-db`, one thread owns the connection), uniqueness constraints and a full-text index (`db.index.fulltext.queryNodes` for product search), `EXISTS { }` subqueries and pattern predicates, `shortestPath` over typed variable-length relationships (the "Why this product?" chain), variable-length paths for the rings (`IS_A*0..4` down the ingredient taxonomy, `PART_OF*0..8` up and down the company tree), an explicit transaction rolled back for "what if this plant were recalled" (`GET /api/whatif/plant/{code}`: a fictitious recall written, its rings read, then ROLLBACK; 249,059 nodes before, 249,060 inside, 249,059 after), read-only opens (`read_only=True` in scripts, `--read-only` for the CLI and MCP), the MCP server (`relate serve --mcp stdio`, run by the user on a file loaded from its URL; the public host serves the food tools only), the CLI as the agent's only tool runner, and the WebAssembly build (`relate-wasm` 1.6.0, in a Web Worker) for the in-browser playground: the whole graph as a durable OPFS store, written ahead of time by the same engine running in Node ([scripts/make_wasm_image.mjs](../scripts/make_wasm_image.mjs)) and opened in the tab as is. The Relate CLI's `--load` reads a store from an https URL into memory: the [no-clone line](TRY-WITHOUT-CLONE.md) of the README uses it on a 0.5 MB cut of the graph.

**Why a graph and not SQL:** the question is a path whose next hop changes with each lead (time, country, allergen, additive, brand family, ingredient, group). Each lead is one more pattern or one more `WHERE` on the same path, not a new pipeline.

## AI usage, in full

Whopakit was built with AI coding agents (Claude Code) under human direction: a person set the goals, made the product and data decisions, and reviewed the results; agents wrote most of the code, tests and documentation. The illustrations were generated with GPT Image 2 and Nano Banana; they show no real brand, logo or plant number (the code on the oval card is the fictional `FR 00.000.000 CE`). The in-app agent uses a model through OpenRouter (DeepSeek by default) or Claude Code, only to write read-only Cypher. Two data steps use a model through OpenRouter: English titles for the notices in other languages (shown next to the original, `title_en`), and reading oval marks and barcodes on the pack photos of notices (barcodes are also decoded without a model; a link is kept only when that plant or barcode is in the graph; marks read right on 44 of 50 photos in a hand check). Every number in the app and in this README comes from the datasets above, computed by the code in this repository. Screenshots and the walkthrough are captures of the app running on the real data (`python scripts/screenshots.py`, `python scripts/walkthrough.py`).
