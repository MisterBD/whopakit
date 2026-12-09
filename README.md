<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.svg"><img src="docs/logo.svg" alt="Whopakit" width="260"></picture></p>

# Whopakit (who packs it?)

On 29 January 2025, a Morbier cheese was recalled in France. The notice also printed the oval mark from its pack, `FR 25.155.001 CE`: the plant that made it. We followed it. That plant packs about 140 other products under two dozen brands, and 8 of them were recalled within three weeks.

<p align="center"><img src="docs/screenshots/walkthrough.gif" alt="The app in 15 seconds: a Morbier barcode, its recalls, its plant, 141 sister products, the graph and the Cypher."></p>

**A recall is one point. Whopakit draws rings around it: same plant (2 hops), same ingredient (up to 7), same group (8). Each ring is a lead with a measured strength, never a verdict.**

About 160,000 food products, 19,000 EU plants, 11,500 official recalls from 24 European countries, {{V10:groups_round}} industrial groups and {{V10:ingredients_round}} ingredients, in one [Relate](https://relatedb.ai) file (Neo4j's embedded graph database).

## Try it

- **The app**, no account, on a phone or a laptop: [the Morbier recall and its rings](https://whopakit.org/#/recall/17265).
- **In your browser**, no server: [Relate's WebAssembly build opens the graph inside the tab](https://whopakit.org/static/play/index.html), with PROFILE and ready questions.
- **With your own AI**, over MCP: `claude mcp add --transport http whopakit https://mcp.whopakit.org/tools/mcp`
- **From your terminal, without cloning**: a Cypher query on a 0.5 MB cut of the graph, loaded from its URL by the [Relate CLI](https://relatedb.ai) (`curl -sSfL https://relatedb.ai/install.sh | bash`; Windows: `irm https://relatedb.ai/install.ps1 | iex`).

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

`--load` reads the file into memory and keeps nothing. Other ways (`uv`, PowerShell) and more queries: [docs/TRY-WITHOUT-CLONE.md](docs/TRY-WITHOUT-CLONE.md).

## What was checked

Each line is a measure, with the command that reruns it. Run on 9 December 2026, store v9; outputs in [docs/JUDGES.md](docs/JUDGES.md).

- **The story, by Cypher: 3 of 3 checks, 130 of 130 tests.** Recall 17265 names plant `FR-25-155-001`, which makes 142 other products: 7 recalled before it, 8 after. `python scripts/verify.py && python -m pytest`
- **An independent recount: 4,613 of 4,613.** Plain Python, without Relate, recomputes from the raw files the sister products of every French recall that names a plant: it agrees with the Cypher (289,412 compared). `python scripts/crosscheck.py store/sameplant.rl`
- **Ring 1, backtested on official notices: x8.3.** After a first recall at a plant, 357 of 1,222 plants (29%) got another notice within 90 days, against 3.5% of similar plants (95% interval 7.4 to 9.2; x4.2 against plants that also had recalls before). `curl -s https://mcp.whopakit.org/api/recalls/cascade-backtest`
- **Rings 2 and 3, the same way.** Same ingredient: {{V10:ring2_result}}. Same group: {{V10:ring3_result}}. `{{V10:ring23_command}}`
- **Graph versus web search: 24 of 25 against 13 of 25.** Same model, 25 food questions, our MCP tools or web search only; with a join or a count, 11 of 12 against 2 of 12 ([bench/RESULTS.md](bench/RESULTS.md), store v8). `cd bench && python3 run.py --force`

## How Relate is used

One Relate file, `store/sameplant.rl`, opened in-process: no database server. Every API answer returns its Cypher. More: [docs/RELATE.md](docs/RELATE.md).

| Relate feature | Where it works in Whopakit | See it |
|---|---|---|
| Single-file store | the app and API (embedded Python), the tests, the CLI, Relate's MCP server and the desktop app read the same file; the browser opens an image of it made by the same engine | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| `--load` from an https URL | the 0.5 MB Morbier cut, queried without cloning | [the line above](#try-it) |
| Fixed path, 2 hops | ring 1: recall `AT_PLANT` plant `<-MADE_AT-` products, split by the dates of their own notices | [recall 17265](https://whopakit.org/#/recall/17265) |
| Variable-length paths | ring 2 down the ingredient taxonomy (`IS_A*0..4`), ring 3 up the company tree (`PART_OF*1..8`) | {{V10:rings_link}} |
| `shortestPath` on typed relationships | "Why this product?": the chain from a recall to any product, up to 8 hops | [why](https://whopakit.org/#/why/17265/3760074963249) |
| `EXISTS { }` subqueries, full-text index | sister products filtered by date and country; product search (`db.index.fulltext.queryNodes`) | `GET /api/search?q=morbier` |
| PROFILE | the plan of each answer, drawn under it | [In your browser](https://whopakit.org/static/play/index.html) |
| WebAssembly build and OPFS | the graph opened in a Web Worker, kept in the browser's private file system | same page |
| MCP server, read-only, safe mode | `https://mcp.whopakit.org/mcp` (`get_schema`, `read_cypher`); writes refused | [docs/MCP.md](docs/MCP.md) |
| CLI as an agent tool, memory in the graph | the in-app agent runs `relate` on a read-only copy, then writes `(:AgentRun)-[:RAN]->(:AgentQuery)` back | [docs/AGENT-API.md](docs/AGENT-API.md) |

**Why a graph:** each ring is one more pattern on the same path, not a new pipeline. Time, country, allergen, ingredient or group is one more `MATCH` or `WHERE`. **Why one file:** it can be copied, attached to an investigation, checked by sha256 and opened offline; what you check is what the app serves.

## The rings

| Ring | Path | Example | Measured strength |
|---|---|---|---|
| 0. Same barcode | `(:Recall)-[:RECALLS]->(:Product)`, 1 hop | the product named by the notice | official |
| 1. Same plant | recall, plant, products: 2 hops | Morbier 17265: 142 sister products, 8 recalled within three weeks | x8.3 (7.4 to 9.2); x4.2 against plants with earlier recalls |
| 2. Same ingredient | recall, ingredient, taxonomy, products, plants: up to 7 hops | {{V10:ring2_example}} | {{V10:ring2_strength}} |
| 3. Same group | plant, operator, parent companies, other plants and brands: up to 8 hops | {{V10:ring3_example}} | {{V10:ring3_strength}} |

A ring says where to look first. Sharing a plant, an ingredient or a group says nothing about a lot: always read the lot numbers and dates of each official notice.

## Architecture

<picture>
  <source media="(max-width: 700px) and (prefers-color-scheme: dark)" srcset="docs/graph-schema-compact-dark.svg">
  <source media="(max-width: 700px)" srcset="docs/graph-schema-compact.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/graph-schema-dark.svg">
  <img src="docs/graph-schema.svg" alt="The graph schema, read from the store: Plant at the centre, Recall and Product around it, with node and relationship counts.">
</picture>
<p align="center"><sub>Drawn from the store itself by <code>python scripts/schema_figure.py store/sameplant.rl</code>. {{V10:schema_figure}}</sub></p>

- **Data:** `Product`, `Plant`, `Brand`, `BrandFamily`, `Country`, `Recall`, `Additive`, `Source`, {{V10:new_labels}}. The core walk is `(:Recall)-[:AT_PLANT]->(:Plant)<-[:MADE_AT]-(:Product)<-[:RECALLS]-(:Recall)`.
- **Build:** `build.py` turns open data extracts into the `.rl` file in about 3 minutes; `scripts/fetch_store.sh` downloads the release file instead (sha256 checked).
- **Serve:** a FastAPI app (`app.py`) where every route is one or a few Cypher queries; two MCP servers; the browser page runs Relate's WebAssembly build on an image written ahead of time by the same engine in Node.
- **Check:** `scripts/verify.py`, `scripts/crosscheck.py`, 130 tests in CI on the committed example, and a daily comparison with the live French recall feed.

Data model, three real queries from `app.py`, and the full list of Relate features: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Exact counts: [docs/NUMBERS.md](docs/NUMBERS.md).

## What you can do with it

- **Scan a barcode**: is it recalled, which plant packed it, its sister products, scores, additives with their sources, allergens handled in the plant.
- **Check a recall**: every sister product, sorted into recalled before, recalled later and to check, with an "as of" date and a country filter.
- **Ask why**: the path from a recall to one product, link by link, with the product's own notices and lots.
- **Check a whole range** (quality teams): up to 500 barcodes against one recall, CSV export, plain Cypher.
- **Read recalls from 24 European countries**, each saying how it reaches the graph (barcode, health mark, pack photo or brand name only): [docs/EUROPE.md](docs/EUROPE.md).
- **Brand pages**, a cascade replay, a Galaxy of the most connected plants, an agent that writes read-only Cypher, 8 languages, an installable app, and a [desktop app](https://github.com/MisterBD/whopakit/releases/tag/desktop-v1.1.0) for macOS, Windows and Linux that works offline (store v9).

Every feature with its link and a screenshot: [docs/FEATURES.md](docs/FEATURES.md). The two backtests in full: [docs/BACKTESTS.md](docs/BACKTESTS.md).

## Run it yourself

<a href="https://github.com/MisterBD/whopakit/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/MisterBD/whopakit/actions/workflows/ci.yml/badge.svg"></a> <a href="https://github.com/MisterBD/whopakit/actions/workflows/daily-check.yml"><img alt="Daily data check" src="https://github.com/MisterBD/whopakit/actions/workflows/daily-check.yml/badge.svg"></a> <img alt="Relate 1.5.0" src="https://img.shields.io/badge/Relate-1.5.0-4C7DFF"> <img alt="License MIT" src="https://img.shields.io/badge/license-MIT-C9654C">

Python 3.10 or later; no database server, no key.

```bash
git clone https://github.com/MisterBD/whopakit.git && cd whopakit
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt            # relate-db 1.5.0, fastapi, uvicorn
python scripts/verify.py                   # on the committed example, examples/morbier.rl
./scripts/fetch_store.sh                   # the full store, sha256 checked
./run.sh                                   # http://127.0.0.1:8000
```

Rebuild from the committed extracts, tests, desktop app and local MCP: [docs/SETUP.md](docs/SETUP.md) and [docs/MCP.md](docs/MCP.md).

## Data and licences

| Source | Used for | Licence |
|---|---|---|
| [Open Food Facts](https://world.openfoodfacts.org/) | products, health marks, brands, countries, scores, allergens, ingredients and their taxonomy, additives | ODbL 1.0 (database), DbCL (contents), images CC BY-SA |
| [RappelConso](https://rappel.conso.gouv.fr/) via [data.economie.gouv.fr](https://data.economie.gouv.fr/explore/dataset/rappelconso-v2-gtin-espaces/) | official French recalls: barcodes, health marks, lots | Licence Ouverte 2.0 (Etalab) |
| Food safety authorities of 23 other European countries and the EU's RASFF Window | official recall notices | each authority's terms, listed per source in [docs/EUROPE.md](docs/EUROPE.md); Austria and Luxembourg left out |
| National lists of approved plants ([France, DGAL](https://fichiers-publics.agriculture.gouv.fr/dgal/ListesOfficielles/)), EU TRACES | official name and town of plants | public sector information, with attribution; operators who are natural persons shown by town only |
| [Wikidata](https://www.wikidata.org/) and the French company register ([recherche-entreprises.api.gouv.fr](https://recherche-entreprises.api.gouv.fr/)) | who owns a brand, who operates a plant, parent companies; companies only, no person is stored | CC0; Licence Ouverte 2.0 {{V10:group_sources_check}} |
| EFSA opinions, EU law, IARC and peer-reviewed studies | additive risk levels (32 sources, each opened and checked) | cited and linked, not copied |
| Brand logos | product cards, plant pages, graphs | Wikimedia Commons and the brands' own sites; trademarks belong to their owners ([CREDITS.md](static/assets/CREDITS.md)) |

Extract dates and rebuild commands: [DATA.md](DATA.md). Brand names appear as data only: no brand is involved in this project or endorses it.

## Limits

- **Same plant does not mean affected.** A sister product shares the plant, not necessarily the line, the recipe or the batch. The same goes for an ingredient or a group.
- **A plant code can be a repacking or cutting site**, not the original maker.
- **Open Food Facts is contributor data**, a snapshot of 8 December 2026; about half of the products have allergen data.
- **Backtests are leads, not predictions**, and they use French notices only.
- **Recalls outside France link thinly**: few authorities print the oval mark, so most of their notices only name a brand family, which says nothing about a product or a plant.
- **The store is not updated live**: a daily job counts the new French notices a rebuild would link.

More: [docs/BACKTESTS.md](docs/BACKTESTS.md), [docs/EUROPE.md](docs/EUROPE.md).

## AI usage

Built with AI coding agents (Claude Code) under human direction: a person set the goals, made the product and data decisions and reviewed the results; agents wrote most of the code, tests and documentation. The illustrations were generated with GPT Image 2 and Nano Banana and show no real brand or plant number. Models are used, through OpenRouter, for two data steps (English titles of foreign notices; oval marks read on pack photos, right on 44 of 50 in a hand check) and by the in-app agent, only to write read-only Cypher. Every number here is computed by the code in this repository from the datasets above.

## History

An earlier version, Same Plant, took 2nd place at the AI Tinkerers x Neo4j hackathon in Paris on 8 December 2026. Built for the Relate by Neo4j hackathon: barcode scan and product pages, official plant names, additives and scores, the assortment check, two MCP servers, the whole graph in the browser, the benchmark, the daily check, the independent recount and the tests; recalls from 24 European countries, brand pages, the cascade backtest and the desktop app (store v9); the ingredient and group rings (store v10).

## License

Code: MIT ([LICENSE](LICENSE)). Derived data: ODbL, with the credits above; the recall notices of the other European authorities keep their own terms ([docs/EUROPE.md](docs/EUROPE.md)).

---

<details>
<summary><b>For the Relate by Neo4j judges</b>: each criterion, where to look, how to rerun it</summary>

<br>

A step-by-step path with expected outputs, from the browser to a fresh clone: [docs/JUDGES.md](docs/JUDGES.md) (about 5 minutes).

| Criterion (weight) | Where to look | Rerun it |
|---|---|---|
| **Relate and connected context** (30) | [How Relate is used](#how-relate-is-used) and [the rings](#the-rings): one `.rl` file read by six surfaces, paths of 2 to 8 hops, `shortestPath`, full-text search, PROFILE, the WebAssembly build, Relate's MCP server, agent memory written into the graph, `--load` from a URL. Details: [docs/RELATE.md](docs/RELATE.md). | the no-clone line in [Try it](#try-it) |
| **Functionality and completeness** (25) | [Try it](#try-it), [What you can do](#what-you-can-do-with-it), [docs/FEATURES.md](docs/FEATURES.md): scan, recall check, why this product, assortment check, 24 countries, brand pages, browser page, 2 MCP servers, desktop app. | `python -m pytest` (130 tests) |
| **Usefulness** (20) | The Morbier at the top; [the rings](#the-rings) and their backtests ([docs/BACKTESTS.md](docs/BACKTESTS.md)); a daily job compares new official notices with the graph. For quality teams, inspectors, journalists and shoppers. | `curl -s https://mcp.whopakit.org/api/recalls/cascade-backtest` |
| **Documentation and reproducibility** (15) | This README, [docs/JUDGES.md](docs/JUDGES.md), [docs/NUMBERS.md](docs/NUMBERS.md), [DATA.md](DATA.md), [AGENTS.md](AGENTS.md), [llms.txt](llms.txt), CI, the store as a [release asset with its sha256](https://github.com/MisterBD/whopakit/releases/tag/v1.1.0-hackathon), its French part rebuilt by `python build.py`, an independent recount. | `python scripts/crosscheck.py store/sameplant.rl` |
| **Creativity** (10) | The join key is printed on the pack. Rings around a recall instead of a list; time travel ("as of" a date); recalls from 24 countries joined by the mark on the pack; the whole graph in a browser tab; tools that let any assistant answer "who packs it?". | [docs/MCP.md](docs/MCP.md) |

</details>
