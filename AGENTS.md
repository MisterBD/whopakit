# AGENTS.md

Facts about this repository for AI assistants and coding agents. Humans: start with [README.md](README.md).

## What it is

Whopakit (formerly Same Plant) links food products to the EU plants that packed them, read from the oval health mark printed on packs (for example `FR 25.155.001 CE`, stored as plant `FR-25-155-001`), and links official recall notices from 24 European countries (French RappelConso and 23 other national food safety authorities) to those plants and products. The graph is one [Relate](https://relatedb.ai) file (Relate is Neo4j's embedded graph database, Cypher, version 1.5.0). A FastAPI app (`app.py`) serves a web app and a JSON API over it; two MCP servers expose it to AI clients.

Entry for the Relate by Neo4j hackathon (December 2026). Live app: https://whopakit.org (also https://same-plant.vercel.app). Public API and MCP host: https://mcp.whopakit.org.

## Data model

Nodes (counts in store v9, built on 9 December 2026; they change with each rebuild): `Product` 160,710 (`code` = barcode), `Plant` 18,959 (`code`, `country`, `kind` approved or packager, `name`, `town`), `Brand` 20,551, `BrandFamily` 20,118, `Country` 129, `Recall` 11,524 (`id`, `date`, `title`, `title_en`, `health_mark`, `url`, `country`, `authority`, `link`, `hazard`), `Additive` 407, `Source` 32. Total 232,430 nodes, 729,029 relationships.

Relationships: `(:Product)-[:MADE_AT]->(:Plant)`, `(:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(:BrandFamily)`, `(:Product)-[:SOLD_IN]->(:Country)`, `(:Recall)-[:AT_PLANT]->(:Plant)` (health mark in the notice), `(:Recall)-[:RECALLS]->(:Product)` (barcode in the notice), `(:Recall)-[:ISSUED_IN]->(:Country)` (the country whose authority published it), `(:Recall)-[:NAMES_BRAND {how, score}]->(:BrandFamily)` (the notice names the family; no product is said to be recalled), `(:Recall)-[:LIKELY_PRODUCT {score, method}]->(:Product)` (a name match, a lead, never a recall), `(:Product)-[:CONTAINS]->(:Additive)-[:EVIDENCE]->(:Source)`. At run time the agent adds `(:AgentRun)-[:RAN]->(:AgentQuery)` and `(:AgentRun)-[:ABOUT]->(...)`.

Recall ids: French notices keep their RappelConso number (`'17265'`); other countries use `'<cc>-<source>-<id>'` (for example `'de-lmw-...'`). `Recall.link` says how a notice reaches the graph: `barcode`, `health_mark` (either can carry `+photo`, read on the notice's pack photo), `brand_name` (names a brand family only: never say a product or a plant is concerned) or `likely_product`. Sister products, cascades and backtests use `barcode` and `health_mark` links only.

Full schema with properties: [agent_schema.json](agent_schema.json). A "sister product" of a recall is another product `MADE_AT` a plant the recall names (`AT_PLANT`), not recalled by that notice itself. Same plant does not mean affected.

## Run and verify in 3 commands

```bash
pip install -r requirements.txt -r requirements-dev.txt
python scripts/verify.py                 # 3 Cypher checks on examples/morbier.rl, exit code 0 when they pass
python -m pytest                         # API tests on a copy of examples/morbier.rl, no network
```

Full store: `./scripts/fetch_store.sh` (GitHub release asset, sha256 checked) or `python build.py` (from `data/extract/`), then `./run.sh` (http://127.0.0.1:8000). Store path: `store/sameplant.rl`, or `SP_STORE=/path/to/file.rl`.

## Where the evidence is

| Claim | Evidence |
|---|---|
| Recall 17265: 142 sister products, 7 recalled before, 8 later, 127 never | `scripts/verify.py`, `tests/test_api_example.py`, `GET /api/recall/17265` |
| The Cypher agrees with an independent plain-Python recount | `scripts/crosscheck.py` (29 of 29 French recalls on the example, 4,613 of 4,613 on the full store) |
| Cascade backtest: after a first recall, 29.2% of plants (357 of 1,222) get another notice within 90 days, against 3.5% of similar plants: x8.3 (95% interval 7.4 to 9.2), x4.2 (3.8 to 4.7) against similar plants that also had recalls before | `GET /api/recalls/cascade-backtest`, `cascade_backtest.py` |
| Allergen backtest: 80 of 94 (85.1%), same-size baseline 74.1%, random 46.6% | `GET /api/allergens/backtest`, `app.py` (`allergen_backtest`) |
| Recall notices from 24 countries, link types and their measured precision (brand names 323 of 330, photo marks 44 of 50) | `GET /api/stats`, `GET /api/recalls`, [docs/EUROPE.md](docs/EUROPE.md) |
| Graph counts | `GET /api/stats`, `store/build-meta.json` |
| With the graph tools (MCP), GPT-6.2 answers 24 of 25 food questions right; with web search only, 13 of 25 | [bench/RESULTS.md](bench/RESULTS.md), `bench/run.py` |
| New official notices vs the graph, daily | `scripts/daily_check.py`, `.github/workflows/daily-check.yml` |
| Sources, licences, extract dates | [DATA.md](DATA.md), [docs/EUROPE.md](docs/EUROPE.md) |
| Step-by-step checks with expected outputs | [docs/JUDGES.md](docs/JUDGES.md) |

## Code map

`app.py` (API routes, each one or a few Cypher queries returned in `queries`), `build.py` (raw extracts to the Relate file; `normalize_plant_code` parses the health marks of every European country), `brands.py` (brand pages and recall record), `cascade_backtest.py` (cascade backtest, multi-hop queries), `additives.py` (score and additive helpers), `mcp_tools.py` (food tools MCP server at `/tools/mcp`), `agent_core.py` and `agent_api.py` (agent with a read-only Cypher guard), `public_agent.py` (public agent instance), `static/` (web app, 8 languages in `static/i18n/`; `static/play/` runs Relate's WebAssembly build on the whole graph), `scripts/` (verify, crosscheck, daily check, fetch, extract, title translation, playground store image, schema figure, screenshots and the README walkthrough), `desktop/` (offline desktop app), `tests/`.

## MCP

- `/tools/mcp` (streamable HTTP, JSON responses), 8 tools: `check_barcode`, `recall_sister_products`, `plant_profile`, `why_on_list`, `search`, `list_recalls`, `recall_cascade_backtest`, `allergen_backtest`.
- `/mcp`: Relate's MCP server, read-only and safe mode: `get_schema`, `read_cypher` (argument `statement`; reads need a `LIMIT` or an aggregate).
- Local: `relate serve --database examples/morbier.rl --read-only --mcp stdio`.

## Conventions

No em dash or en dash in authored text (`scripts/check_dashes.py`). Third-party data in `data/` is kept as published. No secrets in the repository: keys come from environment variables (`OPENROUTER_API_KEY`).

## Licences

Code MIT. Derived data ODbL. Sources: Open Food Facts (ODbL), RappelConso (Licence Ouverte 2.0), national lists of approved establishments; the recall notices of other European authorities keep their own terms ([docs/EUROPE.md](docs/EUROPE.md)).
