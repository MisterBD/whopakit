# AGENTS.md

Facts about this repository for AI assistants and coding agents. Humans: start with [README.md](README.md).

## What it is

Whopakit (formerly Same Plant) links food products to the EU plants that packed them, read from the oval health mark printed on packs (for example `FR 25.155.001 CE`, stored as plant `FR-25-155-001`), and links official French recall notices (RappelConso) to those plants and products. The graph is one [Relate](https://relatedb.ai) file (Relate is Neo4j's embedded graph database, Cypher, version 1.5.0). A FastAPI app (`app.py`) serves a web app and a JSON API over it; two MCP servers expose it to AI clients.

Entry for the Relate by Neo4j hackathon (December 2026). Live app: https://whopakit.org (also https://same-plant.vercel.app). Public API and MCP host: https://mcp.whopakit.org.

## Data model

Nodes (counts in the full store built on 8 December 2026; they change with each rebuild): `Product` 160,710 (`code` = barcode), `Plant` 18,959 (`code`, `country`, `kind` approved or packager, `name`, `town`), `Brand` 20,551, `BrandFamily` 20,118, `Country` 128, `Recall` 5,573 (`id`, `date`, `health_mark`, `url`), `Additive` 407, `Source` 32. Total 226,478 nodes, 707,065 relationships.

Relationships: `(:Product)-[:MADE_AT]->(:Plant)`, `(:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(:BrandFamily)`, `(:Product)-[:SOLD_IN]->(:Country)`, `(:Recall)-[:AT_PLANT]->(:Plant)` (health mark in the notice), `(:Recall)-[:RECALLS]->(:Product)` (barcode in the notice), `(:Product)-[:CONTAINS]->(:Additive)-[:EVIDENCE]->(:Source)`. At run time the agent adds `(:AgentRun)-[:RAN]->(:AgentQuery)` and `(:AgentRun)-[:ABOUT]->(...)`.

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
| The Cypher agrees with an independent plain-Python recount | `scripts/crosscheck.py` (29 of 29 recalls on the example, 4,555 of 4,555 on the full store) |
| Allergen backtest: 78 of 92 (84.8%), same-size baseline 74.2%, random 46.7% | `GET /api/allergens/backtest`, `app.py` (`allergen_backtest`) |
| Graph counts | `GET /api/stats`, `store/build-meta.json` |
| With the graph tools (MCP), GPT-6.2 answers 24 of 25 food questions right; with web search only, 13 of 25 | [bench/RESULTS.md](bench/RESULTS.md), `bench/run.py` |
| New official notices vs the graph, daily | `scripts/daily_check.py`, `.github/workflows/daily-check.yml` |
| Sources, licences, extract dates | [DATA.md](DATA.md) |
| Step-by-step checks with expected outputs | [docs/JUDGES.md](docs/JUDGES.md) |

## Code map

`app.py` (API routes, each one or a few Cypher queries returned in `queries`), `build.py` (raw extracts to the Relate file; `normalize_plant_code` parses health marks), `additives.py` (score and additive helpers), `mcp_tools.py` (food tools MCP server at `/tools/mcp`), `agent_core.py` and `agent_api.py` (agent with a read-only Cypher guard), `public_agent.py` (public agent instance), `static/` (web app, 8 languages in `static/i18n/`), `scripts/` (verify, crosscheck, daily check, fetch, extract, screenshots and the README walkthrough), `tests/`.

## MCP

- `/tools/mcp` (streamable HTTP, JSON responses): `check_barcode`, `recall_sister_products`, `plant_profile`, `why_on_list`, `search`, `allergen_backtest`.
- `/mcp`: Relate's MCP server, read-only and safe mode: `get_schema`, `read_cypher` (argument `statement`; reads need a `LIMIT` or an aggregate).
- Local: `relate serve --database examples/morbier.rl --read-only --mcp stdio`.

## Conventions

No em dash or en dash in authored text (`scripts/check_dashes.py`). Third-party data in `data/` is kept as published. No secrets in the repository: keys come from environment variables (`OPENROUTER_API_KEY`).

## Licences

Code MIT. Derived data ODbL. Sources: Open Food Facts (ODbL), RappelConso (Licence Ouverte 2.0), national lists of approved establishments.
