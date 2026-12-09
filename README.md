<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.svg"><img src="docs/logo.svg" alt="Whopakit" width="260"></picture></p>

# Whopakit (who packs it?)

On 29 January 2025, a Morbier was recalled in France. The notice printed the pack's oval mark, `FR 25.155.001 CE`: the plant that made it. That plant packs about 140 other products under two dozen brands, and 8 of them were recalled within three weeks.

<p align="center"><img src="docs/screenshots/walkthrough.gif" alt="The app in 15 seconds: a Morbier barcode, its recalls, its plant, the other products made there, the graph and the Cypher."></p>

**A recall is one point. Whopakit draws rings around it: same plant (2 hops), same ingredient (up to 6 hops), same group (6 hops on our showcase recall). Each ring is a lead with a measured strength, never a verdict.**

About 160,000 food products, 19,000 plants, 11,500 official recalls from 24 European countries, 7,000 companies and 1,300 ingredients, in one [Relate](https://relatedb.ai) file (Neo4j's embedded graph database).

## Try it

- **A recall and its rings**, no account: [recall 4157](https://whopakit.org/#/recall/4157). **The oval check** on the recalled Morbier: [its barcode](https://whopakit.org/?lang=en#/product/3250392551063).
- **In your browser**, no server: [Relate's WebAssembly build opens the whole graph in the tab](https://whopakit.org/static/play/index.html).
- **With your own AI**, over MCP: `claude mcp add --transport http whopakit https://mcp.whopakit.org/tools/mcp`
- **From your terminal, without cloning**: a Cypher query on a 0.5 MB cut of the graph, loaded from its URL by the [Relate CLI](https://relatedb.ai) (`curl -sSfL https://relatedb.ai/install.sh | bash`).

```bash
relate --load https://whopakit.org/static/data/morbier.rl --mode table "
  MATCH (r:Recall {id: '17265'})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(p:Product)
  WHERE NOT (r)-[:RECALLS]->(p)
  OPTIONAL MATCH (p)<-[:RECALLS]-(r2:Recall)
  WITH r, pl, p, min(r2.date) AS first
  RETURN pl.code AS plant, count(p) AS sister_products,
         count(CASE WHEN first <= r.date THEN 1 END) AS recalled_before,
         count(CASE WHEN first > r.date THEN 1 END) AS recalled_later"
```
```text
+-----------------+-----------------+-----------------+----------------+
| plant           | sister_products | recalled_before | recalled_later |
+-----------------+-----------------+-----------------+----------------+
| "FR-25-155-001" | 142             | 7               | 8              |
+-----------------+-----------------+-----------------+----------------+
```

`--load` reads the file into memory and keeps nothing. Windows, `uv` and more queries: [docs/TRY-WITHOUT-CLONE.md](docs/TRY-WITHOUT-CLONE.md).

## What was checked

Each line: a measure and the command that reruns it (9 December 2026; outputs in [docs/JUDGES.md](docs/JUDGES.md)).

- **The Morbier story, rechecked by Cypher (3 checks), and 135 tests.** `python scripts/verify.py && python -m pytest`
- **An independent recount: 4,613 of 4,613.** Plain Python, without Relate, recomputes the sister products of every French recall naming a plant (289,412 compared). `python scripts/crosscheck.py store/sameplant.rl`
- **Ring 1, same plant: about 4 times.** After a first recall at a plant, a new episode (not the same hazard within 7 days, lot or product) followed within 90 days in 14% of cases (175 of 1,222), against 3.5% of similar plants: x4.08 (95% interval 3.47 to 4.72); x8.3 counting every notice.
- **Ring 2, moderate, about 1.7 times; ring 3, context, not a signal.** Same ingredient: x2.88 (1.38 to 5.12) counting every notice, mostly the 2021 ethylene oxide wave; that wave set aside for every product, x1.72 (1.23 to 2.33) per episode (`recheck_tiers.py`), partly the products themselves (x1.41 for other hazards). Same group: x1.05 (0.81 to 1.49) per episode. Rings 1 to 3: `python ring3_backtest.py store/sameplant.rl -o ring3.json`; separate code agrees on 33 of 33: `python verify_episodes.py store/sameplant.rl ring3.json`
- **Graph versus web search: 24 of 25 against 13 of 25.** Same model (GPT-6.2 Sol), 25 food questions, our MCP tools or web search; with a join or a count, 11 of 12 against 2 of 12; graded against the graph, on an earlier French-only build ([bench/RESULTS.md](bench/RESULTS.md)). `cd bench && python3 run.py --force`

## How Relate is used

One Relate file, `store/sameplant.rl`, opened in-process: no database server. Every API answer returns its Cypher. More: [docs/RELATE.md](docs/RELATE.md).

| Relate feature | Where it works in Whopakit | See it |
|---|---|---|
| Single-file store | the app and API (embedded Python), the agent's CLI and Relate's MCP server read the same file; the tests run on a 0.5 MB cut of it, the browser on an image made by the same engine | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| `--load` from an https URL | the 0.5 MB Morbier cut, queried without cloning | [the line above](#try-it) |
| Fixed path, 2 hops | ring 1: recall `AT_PLANT` plant `<-MADE_AT-` products, split by the dates of their own notices | [recall 17265](https://whopakit.org/#/recall/17265) |
| Variable-length paths | ring 2 down the ingredient taxonomy (`IS_A*0..4`), ring 3 up and down the company tree (`PART_OF*0..8`) | [recall 4157](https://whopakit.org/#/recall/4157), `GET /api/recall/4157/rings` |
| Explicit transaction, rolled back | "what if this plant were recalled tomorrow?": a fictitious recall written, its rings read, then ROLLBACK (249,059 nodes before and after) | `GET /api/whatif/plant/FR-72-331-001` |
| `shortestPath` on typed relationships | "Why this product?": the chain from a recall to any product, up to 8 hops | [why](https://whopakit.org/#/why/17265/3760074963249) |
| `EXISTS { }` subqueries, full-text index | sister products filtered by date and country; product search (`db.index.fulltext.queryNodes`) | `GET /api/search?q=morbier` |
| PROFILE, WebAssembly build, OPFS | the plan of each answer drawn under it; the graph opened in a Web Worker, kept in the browser's private file system | [In your browser](https://whopakit.org/static/play/index.html) |
| MCP server, read-only, safe mode | `https://mcp.whopakit.org/mcp` (`get_schema`, `read_cypher`); writes refused | [docs/MCP.md](docs/MCP.md) |
| CLI as an agent tool, memory in the graph | the in-app agent runs `relate` on a read-only copy, then writes `(:AgentRun)-[:RAN]->(:AgentQuery)` back | [docs/AGENT-API.md](docs/AGENT-API.md) |

**Why a graph:** each ring is one more pattern on the same path, not a new pipeline. Time, country, allergen, ingredient or group is one more `MATCH` or `WHERE`. **Why one file:** it can be copied, attached to an investigation, checked by sha256 and opened offline; what you check is what the app serves.

## The rings

Recall 4157 (chicken rillettes, 21 October 2021, ethylene oxide in cayenne pepper). A product counts once, in the closest ring.

| Ring | Path | Recall 4157 | Measured strength |
|---|---|---|---|
| 0. Same barcode | `(:Recall)-[:RECALLS]->(:Product)`, 1 hop | 1 product | official |
| 1. Same plant | recall, plant, products: 2 hops | 247 products | about 4 times per episode; x8.3 counting every notice |
| 2. Same ingredient | recall, ingredient, kinds of it (`IS_A`), products: up to 6 hops | 3,552 products list the pepper | moderate, about 1.7 times per episode |
| 3. Same group | recall, plant, operator, group, sister company, its plant, product | 536 products, 6 hops | context, not a signal |

The taxonomy earns its hops: from a 2021 cream recall naming E410, ring 2 reaches products listing carob seed flour, the same thickener under another name (4 hops through `IS_A`). Crossing rings 2 and 3 on recall 4157 gives 34 products in two other plants of the group (8 ms): a short list to check, not a finding, since the crossing is not backtested. A ring says where to look first, never which lot is affected.

## The barcode is not enough: the oval decides

56 barcodes were recalled by notices naming different French plants, and 76 of 14,223 French food recall notices say it themselves: only packs from one plant are concerned. On the Morbier, the notice concerns `FR 25.155.001 CE`; Open Food Facts (contributor data) gives a second plant for the same barcode, shown as not concerned. Whopakit asks which oval is on your pack; if it cannot be read, the answer is "Plant undetermined: check the oval mark", never "recalled".

## Architecture

<picture>
  <source media="(max-width: 700px) and (prefers-color-scheme: dark)" srcset="docs/graph-schema-compact-dark.svg">
  <source media="(max-width: 700px)" srcset="docs/graph-schema-compact.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/graph-schema-dark.svg">
  <img src="docs/graph-schema.svg" alt="The graph schema, read from the store: Plant at the centre, Recall and Product around it, with node and relationship counts.">
</picture>
<p align="center"><sub>Drawn from the store by <code>python scripts/schema_figure.py store/sameplant.rl</code>, before the group and ingredient layers.</sub></p>

- **Data:** `Product`, `Plant`, `Brand`, `BrandFamily`, `Country`, `Recall`, `Additive`, `Source`, then `Company` (`OPERATED_BY`, `OWNED_BY`, `PART_OF`), `Ingredient` (`HAS_INGREDIENT`, `IS_A`, `CONCERNS_INGREDIENT`) and `Alert`. The core walk is `(:Recall)-[:AT_PLANT]->(:Plant)<-[:MADE_AT]-(:Product)<-[:RECALLS]-(:Recall)`.
- **Build:** `build.py` rebuilds the French part from the committed extracts in about 2 minutes; the release file adds the other countries' notices and the two layers (11 minutes for the full store on our server). `scripts/fetch_store.sh` downloads it, sha256 checked.
- **Serve:** a FastAPI app (`app.py`) where every route is one or a few Cypher queries; two MCP servers; the browser page runs Relate's WebAssembly build on an image written by the same engine in Node.
- **Check:** `scripts/verify.py`, `scripts/crosscheck.py`, 135 tests in CI on the committed example, and a daily comparison with the live French recall feed.

Data model, real queries, exact counts: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/NUMBERS.md](docs/NUMBERS.md).

## What you can do with it

- **Scan a barcode**: is it recalled, which plant packed it, its sister products, scores, additives with their sources, allergens handled in the plant.
- **Check a recall**: its rings, every sister product sorted into recalled before, recalled later and to check, with an "as of" date and a country filter.
- **Ask why**: the path from a recall to one product, link by link, with the product's own notices and lots.
- **Check a whole range** (quality teams): up to 500 barcodes against one recall, CSV export, plain Cypher.
- **Read recalls from 24 European countries**, each saying how it reaches the graph (barcode, health mark, pack photo or brand name only): [docs/EUROPE.md](docs/EUROPE.md).
- **Brand pages**, a Galaxy of plants, an agent that writes read-only Cypher, 8 languages, and a [desktop app](https://github.com/MisterBD/whopakit/releases/tag/desktop-v1.1.0) for macOS, Windows and Linux that works offline (previous store, no rings).

Every feature, with a screenshot: [docs/FEATURES.md](docs/FEATURES.md). Backtests in full: [docs/BACKTESTS.md](docs/BACKTESTS.md).

## Run it yourself

<a href="https://github.com/MisterBD/whopakit/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/MisterBD/whopakit/actions/workflows/ci.yml/badge.svg"></a> <a href="https://github.com/MisterBD/whopakit/actions/workflows/daily-check.yml"><img alt="Daily data check" src="https://github.com/MisterBD/whopakit/actions/workflows/daily-check.yml/badge.svg"></a> <img alt="Relate 1.5.0" src="https://img.shields.io/badge/Relate-1.5.0-4C7DFF"> <img alt="License MIT" src="https://img.shields.io/badge/license-MIT-C9654C">

Python 3.10 or later; no database server.

```bash
git clone https://github.com/MisterBD/whopakit.git && cd whopakit
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt            # relate-db 1.5.0, fastapi, uvicorn
python scripts/verify.py                   # on the committed example, examples/morbier.rl
./scripts/fetch_store.sh                   # the full store, sha256 checked
./run.sh                                   # http://127.0.0.1:8000
```

Only the in-app agent needs a key: your own OpenRouter key in `OPENROUTER_API_KEY`, model in `OPENROUTER_MODEL` (default DeepSeek V4.1 Flash), see [docs/AGENT-API.md](docs/AGENT-API.md). Rebuild, tests, desktop app and local MCP: [docs/SETUP.md](docs/SETUP.md), [docs/MCP.md](docs/MCP.md).

## Data and licences

| Source | Used for | Licence |
|---|---|---|
| [Open Food Facts](https://world.openfoodfacts.org/) | products, health marks, brands, countries, scores, allergens, ingredients and their taxonomy, additives | ODbL 1.0 (database), DbCL (contents), images CC BY-SA |
| [RappelConso](https://rappel.conso.gouv.fr/) via [data.economie.gouv.fr](https://data.economie.gouv.fr/explore/dataset/rappelconso-v2-gtin-espaces/) | official French recalls: barcodes, health marks, lots | Licence Ouverte 2.0 (Etalab) |
| Food safety authorities of 23 other European countries and the EU's RASFF Window | official recall notices | each authority's terms, listed per source in [docs/EUROPE.md](docs/EUROPE.md); Austria and Luxembourg left out |
| National lists of approved plants ([France, DGAL](https://fichiers-publics.agriculture.gouv.fr/dgal/ListesOfficielles/)), EU TRACES | official name, town and operator of plants | public sector information, with attribution; operators who are natural persons shown by town only |
| [Wikidata](https://www.wikidata.org/) and the French company register ([recherche-entreprises.api.gouv.fr](https://recherche-entreprises.api.gouv.fr/), Sirene data) | who owns a brand, parent companies; companies only, no person is stored | CC0; Licence Ouverte 2.0 |
| EFSA opinions, EU law, IARC and peer-reviewed studies | additive risk levels (32 sources, each opened and checked) | cited and linked, not copied |
| Brand logos | product cards, plant pages, graphs | Wikimedia Commons and the brands' own sites; trademarks belong to their owners ([CREDITS.md](static/assets/CREDITS.md)) |

Extract dates and rebuild commands: [DATA.md](DATA.md). Brand names appear as data only: no brand is involved in this project or endorses it.

## Limits

- **Same plant does not mean affected.** A sister product shares the plant, not necessarily the line, the recipe or the batch. The same goes for an ingredient or a group.
- **A plant code can be a repacking or cutting site**, not the original maker.
- **A snapshot**: Open Food Facts (contributor data) of 8 December 2026, notices up to that day; "not recalled" means no notice in it.
- **Backtests are a retrospective reconstruction, not predictions**: notices as published at each date, product-to-plant links from today's Open Food Facts; French notices only.
- **Recalls outside France link thinly**: few authorities print the oval mark, so most of their notices only name a brand family.
- **The store is not updated live**: a daily job counts the new French notices a rebuild would link.

## AI usage

Built with AI coding agents (Claude Code) under human direction: a person set the goals, made the product and data decisions and reviewed the results; agents wrote most of the code, tests and documentation. Illustrations: GPT Image 2 and Nano Banana, no real brand or plant number. Models are used, through OpenRouter, for two data steps (English titles of foreign notices; oval marks read on pack photos, right on 44 of 50 in a hand check) and by the in-app agent, only to write read-only Cypher. Every number here is computed by code from the data above.

## History

**Timeline.** 8 December 2026, inside the contest period: started as Same Plant at the AI Tinkerers x Neo4j hackathon in Paris (2nd place): a recall, its plant, the plant's other products. Built after that, for this contest: barcode scan, official plant names, additives and scores, the assortment check, two MCP servers, the whole graph in the browser, the benchmark, the daily check, the recount and the tests; recalls from 24 countries, brand pages, the backtests, the desktop app; the ingredient and group rings, the oval check, the "what if" rollback.

## License

Code: MIT ([LICENSE](LICENSE)). Derived data: ODbL, with the credits above; the recall notices of the other European authorities keep their own terms ([docs/EUROPE.md](docs/EUROPE.md)).

---

<details>
<summary><b>For the Relate by Neo4j judges</b>: each criterion, where to look, how to rerun it</summary>

<br>

A step-by-step path with expected outputs: [docs/JUDGES.md](docs/JUDGES.md) (about 5 minutes).

| Criterion (weight) | Where to look | Rerun it |
|---|---|---|
| **Relate and connected context** (30) | [How Relate is used](#how-relate-is-used), [the rings](#the-rings), [docs/RELATE.md](docs/RELATE.md): one file, six surfaces, variable-length paths, a rolled-back transaction, WebAssembly, MCP. | the no-clone line in [Try it](#try-it) |
| **Functionality and completeness** (25) | [Try it](#try-it), [What you can do](#what-you-can-do-with-it), [docs/FEATURES.md](docs/FEATURES.md). | `python -m pytest` (135 tests) |
| **Usefulness** (20) | A retailer's quality team, when a supplier plant has a recall: what to check first ([the rings](#the-rings), [docs/BACKTESTS.md](docs/BACKTESTS.md)), and the oval before "recalled". | `curl -s https://mcp.whopakit.org/api/recall/4157/rings` |
| **Documentation and reproducibility** (15) | This README, [docs/JUDGES.md](docs/JUDGES.md), [docs/NUMBERS.md](docs/NUMBERS.md), [DATA.md](DATA.md), CI, an independent recount. | `python scripts/crosscheck.py store/sameplant.rl` |
| **Creativity** (10) | The join key is printed on the pack; rings around a recall; the oval that changes the answer; a "what if" before the recall exists. | [docs/MCP.md](docs/MCP.md) |

</details>
