# Same Plant

**Live demo: https://same-plant.vercel.app** (static snapshot of the app; run it locally for live Relate queries)

**When a food product is recalled in Europe, Same Plant shows every other product made in the same plant, under other brands and in other countries: which ones already have their own recall, and which ones to check first.**

Built for the AI Tinkerers x Neo4j hackathon (Paris, 8 December 2026) and the Relate by Neo4j Hackathon.

## Use case

Every animal-origin food sold in the EU (meat, fish, milk, cheese, eggs, ready meals) carries an oval **health mark**, for example `FR 25.155.001 CE`, that identifies the plant. The same plant often packs for national brands and supermarket own labels sold in many countries, but that link is printed on no label in plain words. A recall notice names one product. Quality teams at retailers and brands, food safety authorities and journalists cannot easily see the **sister products** made in the same plant.

Same Plant links open product data to official recall notices through the plant code, so the question "after this recall, what else should I check?" becomes a 2 to 3 hop graph query.

- **Recall blast radius**: from a real recall (Morbier cheese, January 2025, plant FR 25.155.001), 142 sister products from the same plant; 15 already have their own recall notice (red, with the official link), the others are flagged "to check" (grey).
- **Recall cascade replay**: a real cascade from September 2022 (plant FR 79.299.001: 21 notices, 14 brands, 12 days). On day 0, the graph already pointed at those brands.
- **Who really makes it?**: plants ranked by how many brand families and countries they supply.
- **Galaxy**: a WebGL map of the most connected European plants, brand families and countries.

Same plant does not mean affected: sister products are the ones to check first, not contaminated products. A plant code can also be a repacking site. Always read the lot and dates on each official notice.

## How it uses Relate

- **Mode: single file** (`store/sameplant.rl`, built locally by `build.py`).
- **Why this mode**: the whole investigation context (products, plants, brands, countries, recalls) travels as one portable file that an app, a CLI or an AI agent can open in-process, with no database server, and query offline in milliseconds.
- **What the graph models**:

```
(:Product)-[:MADE_AT]->(:Plant)
(:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(:BrandFamily)
(:Product)-[:SOLD_IN]->(:Country)
(:Recall)-[:RECALLS]->(:Product)      by barcode
(:Recall)-[:AT_PLANT]->(:Plant)       by health mark
```

About 226,000 nodes and 549,000 relationships. Every view of the web app shows the exact Cypher sent to Relate and its run time.

The same file can be served to an AI agent over MCP (`relate serve --database store/sameplant.rl --read-only --mcp stdio`, tools `read_cypher` and `get_schema`).

## Setup and run

Prerequisites: Python 3.10 or later.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export RELATE_TELEMETRY=0
python build.py            # builds store/sameplant.rl from data/extract/ (about 1 minute)
./run.sh                   # http://127.0.0.1:8000
```

The Galaxy view is at `http://127.0.0.1:8000/static/galaxy/index.html` (try `#focus=nestle`).

## Where the data lives

- Inputs (committed): `data/extract/off-plants-extract-v2.tsv.gz` (Open Food Facts products with an EU plant code) and `data/extract/rappelconso.json.gz` (French official recall notices).
- Persistent store: `store/sameplant.rl`, created by `python build.py` (93 MB, not committed yet).

## Data and licences

See [DATA.md](DATA.md). Open Food Facts (ODbL, product images CC BY-SA) and RappelConso (Licence Ouverte 2.0). Brand names appear as data only.

## Status and next steps

Working prototype built in one afternoon. Next: a backtest on all past recalls, one Relate file per recall investigation (including `relate pull` from Neo4j), a browser version on Relate WASM, UK FSA recalls, and a recall-triage agent that asks a human before notifying anyone.

## AI usage

Built with AI coding agents (Claude Code with Claude Opus 5.5) directed by the author; the idea was reviewed by Claude Fable 5.2 and GPT-6.2 Astra. Data and numbers come from the open datasets above, computed by the code in this repository.

## Licence

Code: MIT (see LICENSE). Derived data: ODbL (see DATA.md).
