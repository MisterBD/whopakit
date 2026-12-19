<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.svg"><img src="docs/logo.svg" alt="Whopakit" width="260"></picture></p>

# Whopakit (who packs it?)

**Scan a food pack and see the EU plant that really made it, the other products that plant packs under other brands, and the official recalls around it.**

### [▶ Open the live app: whopakit.org](https://whopakit.org) · [Watch the 2-minute video](https://www.youtube.com/watch?v=mMvGBLU2ZWM)

<p align="center"><a href="https://www.youtube.com/watch?v=mMvGBLU2ZWM"><img src="docs/screenshots/video.jpg" alt="The 2-minute video on YouTube" width="640"></a></p>

| For | What Whopakit gives them | Try it |
|---|---|---|
| Shoppers | scan a barcode: recalled or not, and the plant behind the pack, with its official name | [a recalled Morbier](https://whopakit.org/?lang=en#/product/3250392551063) |
| Quality teams | a recall names one product; Whopakit draws the rings around it (same plant, same ingredient, same group) and checks a whole range against it in seconds | [recall 4157 and its rings](https://whopakit.org/?lang=en#/recall/4157) |
| Food inspectors | each plant's official hygiene inspections next to its recalls; after a recall, the same plant gets another about 4 times as often | [Inspections](https://whopakit.org/?lang=en#/inspections) |
| Journalists | replay a recall cascade day by day; see which brands share the plants with the most recalls | [Cascades](https://whopakit.org/?lang=en#/cascades) |
| AI agents | two MCP servers on the graph: the food tools online, Relate's own on your machine | [Ask the agent](https://whopakit.org/static/agent/index.html) |

One [Relate](https://relatedb.ai) graph of about 250,000 nodes, all open data: Open Food Facts, official recall notices from 24 European countries, the EU lists of approved plants and French inspection results. It also runs [entirely in your browser](https://whopakit.org/static/play/index.html).

**A recall is one point. Whopakit draws rings around it: same plant (2 hops; a new recall there about 4 times as often as at similar plants), same ingredient (up to 6 hops; about 1.7 times), and the plant's group as context (6 hops; measured, no signal). Each ring says where to look first, never which lot is affected.**

## Check it yourself

| What | Where it shows | Check it |
|---|---|---|
| How the graph is used | [one file, six surfaces](#how-relate-is-used); [the rings](#the-rings) are variable-length paths; a rolled-back transaction, WebAssembly, MCP | `relate --load`, [no clone](#try-it) |
| What works today | [a recall and its rings](https://whopakit.org/#/recall/4157), [the oval check](https://whopakit.org/?lang=en#/product/3250392551063), [the whole graph in your browser](https://whopakit.org/static/play/index.html) | `python -m pytest` (136 tests) |
| Why it is useful | what to check first, each ring with [its measured strength](#what-was-checked); "check the oval" before "recalled" | `python scripts/rings_backtest.py store/sameplant.rl` |
| Reproducibility | every number next to its command; a benchmark sealed before any answer; [a 5-minute path](docs/VERIFY.md) | `python scripts/verify.py` |
| The idea | the join key is printed on the pack; a "what if" recall written, read, then rolled back | `GET /api/whatif/plant/FR-72-331-001` |

**With no server of ours:** from a clone, `pip install -r requirements.txt && python scripts/verify.py` runs on the committed 0.5 MB example ([full app](#run-it-yourself)); with no clone, Relate's own MCP server on that same cut: `claude mcp add whopakit-graph -- relate serve --database :memory: --load https://whopakit.org/static/data/morbier.rl --read-only --mcp stdio`, or on the whole graph with `--load https://whopakit.org/static/data/whopakit.rl` (128 MB, loaded in about 10 s) ([docs/MCP.md](docs/MCP.md)).

**Found on the way, filed upstream:** four Relate issues with minimal repros, [#1812](https://github.com/relatedb/relate/issues/1812) (the CLI on Amazon Linux 2023), [#1813](https://github.com/relatedb/relate/issues/1813) and [#1814](https://github.com/relatedb/relate/issues/1814) (safe mode), [#1815](https://github.com/relatedb/relate/issues/1815) (a traversal about 1,000x slower depending on its direction), plus a docs note on [#1137](https://github.com/relatedb/relate/issues/1137).

On 29 January 2025, a Morbier was recalled in France. The notice printed the pack's oval mark, `FR 25.155.001 CE`: the plant that made it. That plant packs about 140 other products under two dozen brands, and 8 of them were recalled within three weeks.

<p align="center"><img src="docs/screenshots/walkthrough.gif" alt="The app in 15 seconds: a Morbier barcode, its recalls, its plant, its sister products, the graph and the Cypher."></p>

> **What the data showed**
> - **The barcode is not enough.** 76 of 14,249 French food recall notices say it themselves: only packs from one plant are concerned. Of the 33 barcodes in the graph that such a notice limits to one oval, 26 have another plant in Open Food Facts. 56 barcodes were recalled by notices naming different French plants.
> - **Knowable on the day.** 98% of the recalled products tied to a plant by barcode (2,540 of 2,587) already had their Open Food Facts page before the notice; with barcode links kept only for those, ring 1 stays x4.12.
> - **Two gaps found in Open Food Facts, ready to report:** its CSV export leaves `allergens` empty for 83% of the products whose `allergens_en` is filled (652,470 of 786,172); 12,488 products list carob seed flour, a legal name of E410, without E410 among their additives ([how](docs/NUMBERS.md#found-in-the-sources)).

## How Relate is used

**Mode: single file.** One Relate store file, `store/sameplant.rl`, opened in-process (not committed, 128 MB: `./scripts/fetch_store.sh` downloads it from release v1.3.0 and checks its sha256; a 0.5 MB cut, `examples/morbier.rl`, is committed); the same graph runs in the browser from an image the engine writes (details in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)).

About 160,000 food products, 19,000 plants, 11,500 official recalls from 24 European countries, 7,000 companies and 1,300 ingredients, in one [Relate](https://relatedb.ai) file (Neo4j's embedded graph database), `store/sameplant.rl`, opened in-process: no database server. Every API answer returns its Cypher. More: [docs/RELATE.md](docs/RELATE.md).

| Relate feature | Where it works in Whopakit | See it |
|---|---|---|
| Single-file store | the app and API (embedded Python), the agent's CLI and Relate's MCP server read the same file; the tests run on a 0.5 MB cut of it, the browser on an image made by the same engine | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| `--load` from an https URL | the 0.5 MB Morbier cut or the whole 128 MB graph, queried or served over MCP without cloning | [Try it](#try-it) |
| Fixed path, 2 hops | ring 1: recall `AT_PLANT` plant `<-MADE_AT-` products, split by the dates of their own notices | [recall 17265](https://whopakit.org/#/recall/17265) |
| Variable-length paths | ring 2 down the ingredient taxonomy (`IS_A*0..4`), ring 3 up and down the company tree (`PART_OF*0..8`) | [recall 4157](https://whopakit.org/#/recall/4157), `GET /api/recall/4157/rings` |
| Explicit transaction, rolled back | "what if this plant were recalled tomorrow?": a fictitious recall written, its rings read, then ROLLBACK (249,137 nodes before and after) | `GET /api/whatif/plant/FR-72-331-001` |
| `shortestPath` on typed relationships | "Why this product?": the chain from a recall to any product, up to 8 hops | [why](https://whopakit.org/#/why/17265/3760074963249) |
| `EXISTS { }` subqueries, full-text index | sister products filtered by date and country; product search (`db.index.fulltext.queryNodes`) | `GET /api/search?q=morbier` |
| PROFILE, WebAssembly build, OPFS | the plan of each answer drawn under it; the graph opened in a Web Worker, kept in the browser's private file system | [In your browser](https://whopakit.org/static/play/index.html) |
| MCP server, read-only | Relate's own (`get_schema`, `read_cypher`), local via `--mcp stdio`: free Cypher stays off our host | [docs/MCP.md](docs/MCP.md) |
| CLI as an agent tool, memory in the graph | the in-app agent runs `relate` on a read-only copy, then writes `(:AgentRun)-[:RAN]->(:AgentQuery)` back | [docs/AGENT-API.md](docs/AGENT-API.md) |

## What was checked

Each line: a measure and the command that reruns it (outputs in [docs/VERIFY.md](docs/VERIFY.md)).

- **Graph versus web search, key sealed first: 38 of 39 against 26 of 39.** 39 food questions on this store, answers committed and hashed before any agent saw a question (commit `e9c08a0`, [SEAL.md](bench/v10/SEAL.md)); Claude with our graph API got 38 in each of three passes, Claude with web search alone 26 in its full pass; with a list or a count, 18 of 19 against 8 of 19. An earlier, unsealed run with GPT-6.2 Sol (the figure quoted in the video) gave 24 of 25 against 13 of 25 ([bench/RESULTS.md](bench/RESULTS.md)). Every reply and its grade: [bench/v10/RESULTS.md](bench/v10/RESULTS.md)
- **Ring 1, same plant: about 4 times.** After a first recall at a plant, a new episode (not the same hazard within 7 days, lot or product) followed within 90 days in 14% of cases (177 of 1,224), against 3.5% of similar plants: x4.12 (95% interval 3.50 to 4.75); x8.3 counting every notice. With barcode links kept only for products already in Open Food Facts before the notice: still x4.12 (3.50 to 4.75; key `as_of_off` of [the output](docs/rings/rings-backtest.json)).
- **Ring 2, moderate, about 1.7 times; ring 3, context, not a signal.** Same ingredient: x2.82 (1.41 to 5.07) counting every notice, mostly the 2021 ethylene oxide wave; that wave set aside for every product, x1.71 (1.29 to 2.18) per episode, partly the products themselves (x1.44 for other hazards). Same group: x1.05 (0.81 to 1.49) per episode. Rings 1 to 3: `python scripts/rings_backtest.py store/sameplant.rl`, recounted apart ([details](docs/BACKTESTS.md#rerun))
- **An independent recount: 4,618 of 4,618.** Plain Python, without Relate, recomputes the sister products of every French recall naming a plant (289,888 compared). `python scripts/crosscheck.py store/sameplant.rl`
- **The Morbier story, rechecked by Cypher (3 checks), and 136 tests.** `python scripts/verify.py && python -m pytest`

## Try it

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
| plant           | sister_products | recalled_before | recalled_later |
| "FR-25-155-001" | 142             | 7               | 8              |
```

`--load` reads the file into memory and keeps nothing. Windows, `uv` and more queries: [docs/TRY-WITHOUT-CLONE.md](docs/TRY-WITHOUT-CLONE.md).

## The rings

Recall 4157 (chicken rillettes, 21 October 2021, ethylene oxide in cayenne pepper). A product counts once, in the closest ring.

| Ring | Path | Recall 4157 | Measured strength |
|---|---|---|---|
| 0. Same barcode | `(:Recall)-[:RECALLS]->(:Product)`, 1 hop | 1 product | official |
| 1. Same plant | recall, plant, products: 2 hops | 247 products | about 4 times per episode; x8.3 counting every notice |
| 2. Same ingredient | recall, ingredient, kinds of it (`IS_A`), products: up to 6 hops | 3,552 products list the pepper | moderate, about 1.7 times per episode |
| 3. Same group | recall, plant, operator, group, sister company, its plant, product | 536 products, 6 hops | context, not a signal |

The taxonomy earns its hops: from a 2021 cream recall naming E410, ring 2 reaches products listing carob seed flour, the same thickener under another name (4 hops through `IS_A`). Crossing rings 2 and 3 on recall 4157 gives 34 products in two other plants of the group (8 ms): a short list to check, not a finding, since the crossing is not backtested. **Why a graph:** each ring is one more pattern on the same path, not a new pipeline.

## The barcode is not enough: the oval decides

On the Morbier, the notice concerns `FR 25.155.001 CE`; Open Food Facts (contributor data) gives a second plant for the same barcode, shown as not concerned. Whopakit asks which oval is on your pack; if it cannot be read, the answer is "Plant undetermined: check the oval mark", never "recalled".

## Architecture

<picture>
  <source media="(max-width: 700px) and (prefers-color-scheme: dark)" srcset="docs/graph-schema-compact-dark.svg">
  <source media="(max-width: 700px)" srcset="docs/graph-schema-compact.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/graph-schema-dark.svg">
  <img src="docs/graph-schema.svg" alt="The graph schema, read from the store: Plant at the centre, Recall and Product around it, with node and relationship counts.">
</picture>
<p align="center"><sub>Drawn from the store by <code>python scripts/schema_figure.py store/sameplant.rl</code>, before the group and ingredient layers.</sub></p>

- **Data:** `Product`, `Plant`, `Brand`, `BrandFamily`, `Country`, `Recall`, `Additive`, `Source`, then `Company` (`OPERATED_BY`, `OWNED_BY`, `PART_OF`), `Ingredient` (`HAS_INGREDIENT`, `IS_A`, `CONCERNS_INGREDIENT`) and `Alert`. The core walk is `(:Recall)-[:AT_PLANT]->(:Plant)<-[:MADE_AT]-(:Product)<-[:RECALLS]-(:Recall)`.
- **Build:** `build.py` rebuilds the French part from the committed extracts in about 2 minutes; the release file adds the other countries' notices and the two layers. `scripts/fetch_store.sh` downloads it, sha256 checked.
- **Serve:** a FastAPI app (`app.py`) where every route is one or a few Cypher queries; two MCP servers; the browser page runs Relate's WebAssembly build on an image written by the same engine.

**Why one file:** it can be copied, checked by sha256 and opened offline; what you check is what the app serves. Data model, real queries, exact counts: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/NUMBERS.md](docs/NUMBERS.md).

## What you can do with it

- **Check a recall**: its rings, every sister product sorted into recalled before, recalled later and to check, with an "as of" date and a country filter.
- **Check a whole range** (quality teams): up to 500 barcodes against one recall, CSV export.
- **Scan a barcode**: is it recalled, which plant packed it, its sister products, scores, additives with their sources.
- **Put inspections next to recalls** (food safety authorities): the official French inspection results (Alim'confiance) joined to the plants by approval number, the oval mark's code. 1,182 of 5,271 French plants have a result in the last 12 months; 37% of plants rated very satisfactory have a recall on record, 35% of those that need improvement. Page `#/inspections`, built by `scripts/inspections_build.py` into `static/data/inspections.json`.
- **Read recalls from 24 European countries**, each saying how it reaches the graph: [docs/EUROPE.md](docs/EUROPE.md).
- **Brand pages**, a Galaxy of plants, an agent that writes read-only Cypher, 8 languages, and a [desktop app](https://github.com/MisterBD/whopakit/releases/tag/desktop-v1.1.0) for macOS, Windows and Linux that works offline (previous store, no rings).

Every feature, with a screenshot: [docs/FEATURES.md](docs/FEATURES.md).

## Run it yourself

<a href="https://github.com/MisterBD/whopakit/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/MisterBD/whopakit/actions/workflows/ci.yml/badge.svg"></a> <a href="https://github.com/MisterBD/whopakit/actions/workflows/daily-check.yml"><img alt="Daily data check" src="https://github.com/MisterBD/whopakit/actions/workflows/daily-check.yml/badge.svg"></a>

Python 3.10 or later; no database server.

```bash
git clone https://github.com/MisterBD/whopakit.git && cd whopakit
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt     # relate-db 1.5.0, fastapi, uvicorn
python scripts/verify.py            # on the committed example, examples/morbier.rl
./scripts/fetch_store.sh            # the full store, sha256 checked
./run.sh                            # http://127.0.0.1:8000
```

Only the in-app agent uses a paid service, and it runs on **your own OpenRouter key**; nothing in this repository holds a real key. Provider: [OpenRouter](https://openrouter.ai) (OpenAI-compatible API). Default model: **DeepSeek V4.1 Flash** (`deepseek/deepseek-v4.1-flash`); the page also offers Claude Haiku 5.5 (`anthropic/claude-haiku-5.5`), GPT-5.6 Luna (`openai/gpt-5.6-luna`), Gemini 3.8 Flash (`google/gemini-3.8-flash`) or any OpenRouter model id that supports tool calling.

- **On the live site, nothing to install:** open [whopakit.org/static/agent/index.html](https://whopakit.org/static/agent/index.html) and click **Ask the agent**: it answers live on a capped demo key held by our API server (30 questions an hour). To use your own key, click **Run it live with your own OpenRouter key**, paste your key in **Your OpenRouter API key**, pick a model, ask. The agent loop runs in your browser tab: model calls go from the tab straight to OpenRouter; our server only runs the read-only food tools (the same as our MCP server, `/tools/mcp`). The key stays in the tab's memory (in `sessionStorage` only if you tick the box) and is sent nowhere else. Each answer shows its tool calls, the Cypher they ran and what the run cost on your key (one short question with the default model: under one cent).
- **Locally:** the same page at `http://127.0.0.1:8000/static/agent/index.html` after `./run.sh` takes the key the same way; or set `OPENROUTER_API_KEY` (and optionally `OPENROUTER_MODEL`) before `./run.sh` to run the server-side agent, see [docs/AGENT-API.md](docs/AGENT-API.md).
- **Without a key of your own**, the page uses the demo key while it lasts, and **Replay a recorded run** always works; everything else (app, API, MCP tools, backtests) needs no key.

Rebuild, tests, desktop app and local MCP: [docs/SETUP.md](docs/SETUP.md), [docs/MCP.md](docs/MCP.md).

## Data and licences

| Source | Used for | Licence |
|---|---|---|
| [Open Food Facts](https://world.openfoodfacts.org/) | products, health marks, brands, countries, scores, allergens, ingredients and their taxonomy, additives | ODbL 1.0 (database), DbCL (contents), images CC BY-SA |
| [RappelConso](https://rappel.conso.gouv.fr/) via [data.economie.gouv.fr](https://data.economie.gouv.fr/explore/dataset/rappelconso-v2-gtin-espaces/) | official French recalls: barcodes, health marks, lots | Licence Ouverte 2.0 (Etalab) |
| Food safety authorities of 23 other European countries and the EU's RASFF Window | official recall notices | each authority's terms, listed per source in [docs/EUROPE.md](docs/EUROPE.md); Austria and Luxembourg left out |
| [Alim'confiance](https://dgal.opendatasoft.com/explore/dataset/export_alimconfiance/) (French Ministry of Agriculture, DGAL) | official inspection results of the last 12 months, joined by approval number; operators' names never taken from it | Licence Ouverte (Etalab) |
| National lists of approved plants ([France, DGAL](https://fichiers-publics.agriculture.gouv.fr/dgal/ListesOfficielles/)), EU TRACES | official name, town and operator of plants | public sector information, with attribution; operators who are natural persons shown by town only |
| [Wikidata](https://www.wikidata.org/) and the French company register ([recherche-entreprises.api.gouv.fr](https://recherche-entreprises.api.gouv.fr/), Sirene data) | who owns a brand, parent companies; companies only, no person is stored | CC0; Licence Ouverte 2.0 |
| EFSA opinions, EU law, IARC and peer-reviewed studies | additive risk levels (32 sources, each opened and checked) | cited and linked, not copied |
| Brand logos | product cards, plant pages, graphs | Wikimedia Commons and the brands' own sites; trademarks belong to their owners ([CREDITS.md](static/assets/CREDITS.md)) |
| [GeoNames](https://www.geonames.org/) | place of the plants outside France on the map (town, postcode) | CC BY 4.0 |
| [Natural Earth](https://www.naturalearthdata.com/) | country outlines of the map | public domain |
| [flag-icons](https://github.com/lipis/flag-icons) | country flags | MIT ([static/brand/flags/LICENSE.txt](static/brand/flags/LICENSE.txt)) |
| [Syne](https://gitlab.com/bonjour-monde/fonderie/syne-typeface) | title face: Wapiti Display is derived from it (softened corners, lining figures, rebalanced spacing) | SIL OFL 1.1 ([static/brand/fonts/OFL.txt](static/brand/fonts/OFL.txt)) |

Extract dates and rebuild commands: [DATA.md](DATA.md). Brand names appear as data only: no brand is involved in this project or endorses it.

## Limits

- **Same plant does not mean affected.** A sister product shares the plant, not necessarily the line, the recipe or the batch. The same goes for an ingredient or a group.
- **A plant code can be a repacking or cutting site**, not the original maker.
- **A snapshot**: Open Food Facts (contributor data) of 8 December 2026, recall notices up to 18 December 2026; "not recalled" means no notice in it.
- **Backtests are a retrospective reconstruction, not predictions**: notices as published at each date, French notices only; the plant on each product page is read from today's Open Food Facts, which dates a page's creation, not its plant code.
- **Recalls outside France link thinly**: few authorities print the oval mark, so most of their notices only name a brand family.
- **The store is not updated live**: a daily job counts the new French notices a rebuild would link.

## AI usage

Built with AI coding agents under human direction: a person set the goals, made the product and data decisions and reviewed the results; agents wrote most of the code, tests and documentation. Illustrations generated with AI, with no real brand or plant number. Language models are used for two data steps (English titles of foreign notices; oval marks read on pack photos, right on 44 of 50 in a hand check) and by the in-app agent, only to write read-only Cypher. Every number here is computed by code from the data above.

## History

**Timeline.** Started on 8 December 2026 as Same Plant: a recall, its plant, the plant's other products. Built after that: barcode scan, official plant names, additives and scores, the assortment check, two MCP servers, the whole graph in the browser, the benchmark, the daily check, the recount and the tests; recalls from 24 countries, brand pages, the backtests, the desktop app; the ingredient and group rings, the oval check, the "what if" rollback.

## Who makes it

Whopakit is a project by [Intégralité](https://integralite.co), an AI integration firm in Paris. Same team: [Au boulot](https://boulot.ai), an AI agent for small businesses and freelancers.

## License

Code: MIT ([LICENSE](LICENSE)). Derived data: ODbL, with the credits above; the recall notices of the other European authorities keep their own terms ([docs/EUROPE.md](docs/EUROPE.md)).
