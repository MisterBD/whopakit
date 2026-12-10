# AGENTS.md

Facts about this repository for AI assistants and coding agents. Humans: start with [README.md](README.md).

## What it is

Whopakit links food products to the EU plants that packed them, read from the oval health mark printed on packs (for example `FR 25.155.001 CE`, stored as plant `FR-25-155-001`), and links official recall notices from 24 European countries (French RappelConso and 23 other national food safety authorities) to those plants and products. Around each recall it draws rings: same barcode, same plant, same ingredient, same corporate group. Each ring is a lead with a measured strength, never a verdict. The graph is one [Relate](https://relatedb.ai) file (Relate is Neo4j's embedded graph database, Cypher, version 1.5.0). A FastAPI app (`app.py`) serves a web app and a JSON API over it; two MCP servers expose it to AI clients.

Entry for the Relate by Neo4j hackathon (December 2026). Live app: https://whopakit.org. Public API and MCP host: https://mcp.whopakit.org.

## Data model

Nodes (counts in store v10, built on 9 December 2026, sha256 `14b23fed...d009`; they change with each rebuild): `Product` 160,710 (`code` = barcode), `Plant` 18,959 (`code`, `country`, `kind` approved or packager, `name`, `town`), `Brand` 20,551, `BrandFamily` 20,118, `Country` 129, `Recall` 11,524 (`id`, `date`, `title`, `title_en`, `health_mark`, `url`, `country`, `authority`, `link`, `hazard`), `Additive` 407, `Source` 32, `Company` 7,266 (`id`, `name`, `country`, `wikidata`, `siren`, `group_id`; legal entities only, no person), `Ingredient` 1,296 (`id` = Open Food Facts taxonomy id, `name`, `allergen`, `e_number`), `Alert` 8,067. Total 249,059 nodes, 1,011,124 relationships.

Relationships: `(:Product)-[:MADE_AT]->(:Plant)`, `(:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(:BrandFamily)`, `(:Product)-[:SOLD_IN]->(:Country)`, `(:Recall)-[:AT_PLANT]->(:Plant)` (health mark in the notice), `(:Recall)-[:RECALLS]->(:Product)` (barcode in the notice), `(:Recall)-[:ISSUED_IN]->(:Country)` (the country whose authority published it), `(:Recall)-[:NAMES_BRAND {how, score}]->(:BrandFamily)` (the notice names the family; no product is said to be recalled), `(:Recall)-[:LIKELY_PRODUCT {score, method}]->(:Product)` (a name match, a lead, never a recall), `(:Product)-[:CONTAINS]->(:Additive)-[:EVIDENCE]->(:Source)`.

Group layer: `(:Plant)-[:OPERATED_BY]->(:Company)`, `(:BrandFamily)-[:OWNED_BY]->(:Company)`, `(:Company)-[:PART_OF]->(:Company)` (subsidiary to parent, up to the group), each with `{source, confidence, kind}`: `kind = 'register'` (official lists, French company register, Wikidata, Open Food Facts owner field) or `'name_match'` (found by name similarity; left out of the rings and the headline numbers unless `links=all`). Ingredient layer: `(:Product)-[:HAS_INGREDIENT {rank}]->(:Ingredient)`, `(:Ingredient)-[:IS_A]->(:Ingredient)` (Open Food Facts taxonomy), `(:Recall)-[:CONCERNS_INGREDIENT {how, confidence}]->(:Ingredient)` (read in the notice text, nothing inferred), `(:Ingredient)-[:IS_ADDITIVE]->(:Additive)`. An `Alert` is an official notice that names an ingredient and links to nothing else in the graph (mostly RASFF notifications): `(:Alert)-[:CONCERNS_INGREDIENT]->(:Ingredient)`, `(:Alert)-[:ISSUED_IN]->(:Country)`; it is never a recall of a product. At run time the agent adds `(:AgentRun)-[:RAN]->(:AgentQuery)` and `(:AgentRun)-[:ABOUT]->(...)`.

Recall ids: French notices keep their RappelConso number (`'17265'`); other countries use `'<cc>-<source>-<id>'` (for example `'de-lmw-...'`). `Recall.link` says how a notice reaches the graph: `barcode`, `health_mark` (either can carry `+photo`, read on the notice's pack photo), `brand_name` (names a brand family only: never say a product or a plant is concerned) or `likely_product`. Sister products, rings, cascades and backtests use `barcode` and `health_mark` links only.

Full schema with properties: [agent_schema.json](agent_schema.json). A "sister product" of a recall is another product `MADE_AT` a plant the recall names (`AT_PLANT`), not recalled by that notice itself. Same plant, same ingredient or same group does not mean affected.

## The rings of a recall

`GET /api/recall/{id}/rings` (MCP tool `recall_rings`), every ring with its Cypher and one example path. A product counts once, in the closest ring.

| Ring | Path | Measured strength (French notices 2021 to 2026, one per episode) |
|---|---|---|
| 0. Same barcode | `(:Recall)-[:RECALLS]->(:Product)` | official |
| 1. Same plant | `(:Recall)-[:AT_PLANT]->(:Plant)<-[:MADE_AT]-(:Product)`, 2 hops | about 4 times: x4.08 (95% interval 3.47 to 4.72); x8.3 counting every notice |
| 2. Same ingredient | `CONCERNS_INGREDIENT`, down the taxonomy (`IS_A*0..4`), `HAS_INGREDIENT`: up to 6 hops | moderate, about 1.7 times: x1.72 (1.23 to 2.33), the 2021 ethylene oxide wave set aside for both groups |
| 3. Same group | plant, operator, `PART_OF*0..8`, sister company, its plants, their products | context, not a signal: x1.05 (0.81 to 1.49) |

Options: `as_of=YYYY-MM-DD` (only the notices known that day count), `links=all` (also the corporate links found by name). A notice limited to one plant by its oval ("only packs marked FR 25.155.001 CE are concerned", `static/data/recall_oval_scope.json`) leaves the other plants of the same barcode out of the rings, in the Cypher as a parameter (`$excluded`), and says so in `scope`.

Other v10 routes: `GET /api/whatif/plant/{code}` (a fictitious recall written in a Relate transaction, its rings read inside it, then rolled back; the answer carries the store counts before, inside and after), `GET /api/group/{id}`, `GET /api/ingredient/{id}` (MCP tool `ingredient_exposure`), `GET /api/alert/{id}`.

## Run and verify in 3 commands

```bash
pip install -r requirements.txt -r requirements-dev.txt
python scripts/verify.py                 # 3 Cypher checks on examples/morbier.rl, exit code 0 when they pass
python -m pytest                         # 136 tests: API on a copy of examples/morbier.rl, rings, what-if, no network
```

Full store: `./scripts/fetch_store.sh` (GitHub release asset, sha256 checked) or `python build.py` (French part, from `data/extract/`; `SP_LAYERS=groups,ingredients` adds the two layers from their own extracts, not in this repository), then `./run.sh` (http://127.0.0.1:8000). Store path: `store/sameplant.rl`, or `SP_STORE=/path/to/file.rl`.

## Where the evidence is

| Claim | Evidence |
|---|---|
| Recall 17265: 142 sister products, 7 recalled before, 8 later, 127 never | `scripts/verify.py`, `tests/test_api_example.py`, `GET /api/recall/17265` |
| The Cypher agrees with an independent plain-Python recount | `scripts/crosscheck.py` (29 of 29 French recalls on the example, 4,613 of 4,613 on the full store) |
| Ring backtests per episode: ring 1 x4.08, ring 2 x1.72, ring 3 x1.05 (no signal) | `python scripts/rings_backtest.py store/sameplant.rl -o rings.json`, recounted by `python scripts/verify_rings.py store/sameplant.rl rings.json` (53 of 53 checks), outputs in [docs/rings/](docs/rings/), [docs/BACKTESTS.md](docs/BACKTESTS.md) |
| Cascade backtest counting every notice: after a first recall, 29.2% of plants (357 of 1,222) get another notice within 90 days, against 3.5% of similar plants: x8.3 (7.4 to 9.2) | `GET /api/recalls/cascade-backtest`, `cascade_backtest.py` |
| Allergen backtest: 80 of 94 (85.1%), same-size baseline 74.1%, random 46.6% | `GET /api/allergens/backtest`, `app.py` (`allergen_backtest`) |
| The oval decides: 76 of 14,223 French food recall notices limit the recall to one plant (30 by the oval, 46 by a code after the barcode) | `static/data/recall_oval_scope.json` (`scope_kind` `oval` and `code_after_barcode`), `GET /api/recall/17265/rings` (`scope`), [docs/NUMBERS.md](docs/NUMBERS.md) |
| "What if" leaves the store as it was (249,059 nodes before and after) | `GET /api/whatif/plant/FR-72-331-001`, `tests/test_v10.py` |
| Recall notices from 24 countries, link types and their measured precision (brand names 323 of 330, photo marks 44 of 50) | `GET /api/stats`, `GET /api/recalls`, [docs/EUROPE.md](docs/EUROPE.md) |
| Graph counts | `GET /api/stats`, `store/build-meta.json`, [docs/NUMBERS.md](docs/NUMBERS.md) |
| With the graph tools (MCP), GPT-6.2 answers 24 of 25 food questions right; with web search only, 13 of 25 | [bench/RESULTS.md](bench/RESULTS.md), `bench/run.py` |
| New official notices vs the graph, daily | `scripts/daily_check.py`, `.github/workflows/daily-check.yml` |
| Sources, licences, extract dates | [DATA.md](DATA.md), [docs/EUROPE.md](docs/EUROPE.md) |
| Step-by-step checks with expected outputs | [docs/JUDGES.md](docs/JUDGES.md) |

## Code map

`app.py` (API routes, each one or a few Cypher queries returned in `queries`; rings, what-if, group, ingredient and alert routes), `build.py` (raw extracts to the Relate file; `normalize_plant_code` parses the health marks of every European country; `SP_LAYERS` adds the layers), `layer_groups.py` and `layer_ingredients.py` (the group and ingredient layers), `brands.py` (brand pages and recall record), `cascade_backtest.py` (cascade backtest, multi-hop queries), `additives.py` (score and additive helpers), `mcp_tools.py` (food tools MCP server at `/tools/mcp`), `agent_core.py` and `agent_api.py` (agent with a read-only Cypher guard), `public_agent.py` (public agent instance), `static/` (web app, 8 languages in `static/i18n/`; `static/play/` runs Relate's WebAssembly build on the whole graph, with six "Relate features" cards in `static/play/features.js`), `scripts/` (verify, crosscheck, rings backtest and its separate recount, daily check, fetch, extract, title translation, playground store image, schema figure, screenshots and the README walkthrough), `desktop/` (offline desktop app), `tests/`.

## MCP

- `/tools/mcp` (streamable HTTP, JSON responses), 10 tools: `check_barcode`, `recall_sister_products`, `plant_profile`, `why_on_list`, `search`, `list_recalls`, `recall_cascade_backtest`, `allergen_backtest`, `recall_rings`, `ingredient_exposure`.
- Relate's own MCP server is not on this host (free Cypher stays off a shared server, by choice): run it locally, `relate serve --database :memory: --load https://whopakit.org/static/data/morbier.rl --read-only --mcp stdio`, tools `get_schema`, `read_cypher` (argument `statement`). `/tools/mcp` takes one JSON-RPC message per POST.
- Local: `relate serve --database examples/morbier.rl --read-only --mcp stdio`.

## Conventions

No em dash or en dash in authored text (`scripts/check_dashes.py`). Third-party data in `data/` is kept as published. No secrets in the repository: keys come from environment variables (`OPENROUTER_API_KEY`).

## Licences

Code MIT. Derived data ODbL. Sources: Open Food Facts (ODbL), RappelConso (Licence Ouverte 2.0), national lists of approved establishments, Wikidata (CC0) and the French company register (Licence Ouverte 2.0) for the group layer; the recall notices of other European authorities keep their own terms ([docs/EUROPE.md](docs/EUROPE.md)).
