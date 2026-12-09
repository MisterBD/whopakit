<p align="center">
  <a href="https://same-plant.vercel.app">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.svg">
      <img src="docs/logo.svg" alt="Same Plant" width="300">
    </picture>
  </a>
</p>

<p align="center"><b>A food recall names one product. The plant behind it may make a hundred others.<br>Same Plant shows you which ones, and why.</b></p>

<p align="center">
  <img alt="Relate 1.5.0" src="https://img.shields.io/badge/Relate-1.5.0-4C7DFF">
  <img alt="Neo4j hackathon" src="https://img.shields.io/badge/Neo4j-hackathon-018BFF">
  <img alt="Open data" src="https://img.shields.io/badge/data-open-19E3C1">
  <img alt="8 languages" src="https://img.shields.io/badge/languages-8-8FB08F">
  <img alt="License MIT" src="https://img.shields.io/badge/license-MIT-FF2D78">
</p>

<h3 align="center">Live demo: <a href="https://same-plant.vercel.app">https://same-plant.vercel.app</a></h3>
<p align="center"><sub>Static snapshot of the app. Run it locally (two commands, below) for live Relate queries and the live agent.<br>
The first version won <b>2nd place at the AI Tinkerers × Neo4j hackathon in Paris (8 December 2026)</b>. This is the version for the <b>Relate by Neo4j</b> hackathon.</sub></p>

---

## TL;DR

- Every animal-origin food sold in the EU carries a small oval mark that identifies the plant it came from (for example `FR 25.155.001 CE`). One plant often packs for many brands, supermarket own labels and countries.
- Same Plant links **160,710 Open Food Facts products** to **18,959 plants**, and **5,573 official French recalls** (RappelConso) to both, in a single **Relate** file (Neo4j's embedded graph database): 226,039 nodes and 549,186 relationships.
- Pick a recall and you get its **sister products**: same plant, other brands, other countries. Each one is sorted into **before** (already had its own recall), **later** (got its own recall after this one) or **check** (no recall found). Ask "why is this one on the list?" and you get the graph path, with the facts behind each link.
- The same graph gives a second lead: for a recall over an **undeclared allergen**, which other products of the plant already list that allergen. In a backtest on 73 such recalls, that was the case **58 times (79%)**, against 44% for a plant picked at random.
- **Same plant does not mean affected.** It means "look here next".

<p align="center">
  <img src="docs/screenshots/cascade.gif" alt="Replay of a real recall cascade: plant FR 79.299.001 sits in the middle of its 36 brand families; from 9 to 21 September 2022 the recalled brands turn red, day by day, while the official notices scroll on the right." width="900">
</p>
<p align="center"><sub>A real cascade, replayed day by day: plant FR 79.299.001, September 2022, 21 notices, 14 brands in red in 12 days.</sub></p>

<table>
  <tr>
    <td width="33%"><a href="docs/screenshots/recall-17265.png"><img src="docs/screenshots/recall-17265.png" alt="Recall check for a Morbier cheese recalled on 29 January 2025: 1 product in this recall, 7 sister products already recalled by their own notice, 8 recalled later, 127 to check, with the as-of date and country filters."></a></td>
    <td width="33%"><a href="docs/screenshots/why-17265-3760074963249.png"><img src="docs/screenshots/why-17265-3760074963249.png" alt="Why this product? The recall prints health mark FR 25.155.001 CE, Open Food Facts lists the same plant code on a Morbier sold by Lidl, which got its own recall 21 days later."></a></td>
    <td width="33%"><a href="docs/screenshots/recall-23907-allergens.png"><img src="docs/screenshots/recall-23907-allergens.png" alt="Undeclared allergens card for a recall over eggs and mustard: in the same plant, 8 of 16 sister products with allergen data contain or may contain at least one of them."></a></td>
  </tr>
  <tr>
    <td align="center"><sub>Recall check: before, later, check</sub></td>
    <td align="center"><sub>Why this product?</sub></td>
    <td align="center"><sub>Shared-plant allergens</sub></td>
  </tr>
  <tr>
    <td><a href="docs/screenshots/recall-17265-graph.png"><img src="docs/screenshots/recall-17265-graph.png" alt="Graph from the recall to its sister products: the plant FR-25-155-001 in the middle, brand families around it, recalled brands in terracotta, countries on the rim."></a></td>
    <td><a href="docs/screenshots/plant-FR-25-155-001-scores.png"><img src="docs/screenshots/plant-FR-25-155-001-scores.png" alt="Score profile of plant FR-25-155-001: 102 of 108 graded products are Nutri-Score D, 48 of 72 are NOVA 3, Green-Score known for 119 of 142 products; milk is the allergen handled there."></a></td>
    <td><a href="docs/screenshots/who-makes-it.png"><img src="docs/screenshots/who-makes-it.png" alt="Who really makes it? EU approved plants ranked by brand families and countries supplied, with the supermarket and brand logos they pack for."></a></td>
  </tr>
  <tr>
    <td align="center"><sub>From the recall to its sister products</sub></td>
    <td align="center"><sub>Plant score profile</sub></td>
    <td align="center"><sub>Who really makes it?</sub></td>
  </tr>
  <tr>
    <td><a href="docs/screenshots/galaxy.png"><img src="docs/screenshots/galaxy.png" alt="Galaxy view focused on Nestle: 421 plants make products for both a big brand and a supermarket own label, sold in 76 countries; the side panel lists the retailers the same plants also supply."></a></td>
    <td><a href="docs/screenshots/agent.png"><img src="docs/screenshots/agent.png" alt="Ask the agent: a recorded run on recall 17265, with each Cypher query the agent wrote, its row count and run time, the answer citing recall ids, plant codes and barcodes, and the agent memory read back from the graph."></a></td>
    <td><a href="docs/screenshots/recall-17265-de.png"><img src="docs/screenshots/recall-17265-de.png" alt="The same recall check in German: Rückrufe, Schwesterprodukte, zu prüfen."></a></td>
  </tr>
  <tr>
    <td align="center"><sub>Galaxy</sub></td>
    <td align="center"><sub>Ask the agent (replay of a real run)</sub></td>
    <td align="center"><sub>Also in de, es, fr, it, nl, pl, pt</sub></td>
  </tr>
</table>

## Why this exists

<img src="docs/hero-800.webp" alt="A wedge of farmhouse cheese on a wooden board next to a card printed with an oval mark reading the fictional code FR 00.000.000 CE." width="360" align="right">

On 29 January 2025, a Petit Prix Morbier cheese was recalled in France. The notice names one product, one barcode, one brand.

The notice also gives the oval mark from the pack: plant `FR 25.155.001`. Follow that code into Open Food Facts and it leads to **142 sister products** under other brands and labels. **7 of them** had already been recalled by their own notice. **8 more** were recalled in the next three weeks, Lidl's Morbier among them, 21 days later. The other 127? The notice does not mention them, and that is not its job. The link is printed on every pack, just never in words.

So the people who have to ask "what else should I check?" (quality teams at retailers and brands, food safety inspectors, journalists, curious shoppers) end up doing it by hand, one barcode at a time.

I built the first version in an afternoon at the **AI Tinkerers × Neo4j hackathon in Paris (8 December 2026)**, where it took 2nd place, to turn that question into a two or three hop graph query. This version, for the **Relate by Neo4j** hackathon, adds the time dimension (before and later), the reasons behind each link, allergens and food scores, and an agent that can query the same file.

<br clear="right">

## What it does

<img src="docs/plant-800.webp" alt="A countryside dairy among green meadows with white vans leaving in several directions." width="360" align="right">

- **Recall check.** Start from a real recall and see every sister product from the same plant, split in three:
  - **before**: it already had its own official notice on or before this recall's date (with the link);
  - **later**: it got its own notice only after this recall, the ones the graph would have put on the list on day one;
  - **check**: same plant, no recall found.

  Two filters re-run the Cypher with parameters, no AI involved: **as of** a date (only the notices published by then count, so you see the list as it looked on the recall day, a week or a month later) and **sold in** a country. For the Morbier recall: 142 sister products, 7 before, 8 later, 127 to check; as of 29 January 2025, 7 before and 135 to check; sold in Germany, 3 products.
- **Why this product?** For any product on the list, the path from the recall to it, link by link: the notice prints health mark `FR 25.155.001 CE`, the plant makes 142 products in the graph, Open Food Facts lists the same plant code on this pack (with a link to check it). Then the product's own notices, kept apart, with their lot numbers, sale period and the number of days before or after the first recall, from the RappelConso record.
- **Shared-plant allergens.** When a recall is about an undeclared allergen (read from the French text of the notice), Same Plant lists the other products of the plant that already declare that allergen, in their recipe or as a "may contain". On the home page, a **backtest** runs the same check on every such recall in the graph: out of **73** notices for an undeclared allergen tied to a plant whose other products have allergen data, **58 (79%)** had at least one other product of that plant listing the allergen. For a plant picked at random, the same allergens show up **44%** of the time. Milk: 20 of 22, eggs: 16 of 18, gluten: 15 of 17. A lead to check, not a prediction (see Limits).
- **Food scores.** Nutri-Score, NOVA (processing) and Green-Score (environment) pills on each product, and a **plant profile** with the distribution over everything made there. Plant `FR-25-155-001`, a cheese plant: **102 of its 108 graded products are Nutri-Score D**, 48 of 72 graded are NOVA 3.
- **Cascade replay.** Replay a real cascade day by day. Plant `FR 79.299.001`, September 2022: 21 notices, 14 brands, 12 days. Press Play and watch the brands go red around the plant.
- **Who really makes it?** EU approved plants ranked by how many brand families and countries they supply. Spoiler: big brands and supermarket own labels often come out of the same door.
- **Galaxy.** A WebGL map of the most connected European plants, brand families and countries, with brand logos in the bubbles: 421 plants make products for both a big brand and a supermarket own label, sold in 76 countries; 1,808 plants supply two or more rival supermarket chains.
- **Ask the agent.** Ask the graph a question in plain language ("Recall 17265 hit a plant: which sister products are sold outside France?"). The agent reads the schema, writes its own Cypher, runs it **read-only**, and answers with recall ids, plant codes and barcodes you can check. You watch every query go by, with its row count and run time. Two flavours:
  - **Local**: Claude Code, headless, plugged into Relate's MCP server (`read_cypher`, `get_schema`) on a read-only copy of the store. Set `AGENT_PROVIDER=claude`.
  - **Public**: a small model through OpenRouter (DeepSeek by default) calling the Relate CLI in `--read-only` mode, behind hard limits (write queries refused before they run, 50 rows, 6 tool turns, 2 minutes, a run quota per hour). This is the default.

  The agent **remembers in the graph**: after each run, the backend (not the model) writes `(:AgentRun)-[:RAN]->(:AgentQuery)` with `[:ABOUT]` links to the recalls, plants and products it cited, and the next run starts by reading those notes. Without a live agent, the page replays recorded runs. Details in [docs/AGENT-API.md](docs/AGENT-API.md).
- **8 languages.** English, French, German, Spanish, Italian, Polish, Dutch and Portuguese, for the app, the agent page and the Galaxy (`?lang=de`, or the language menu). Recall notices stay in French, as published.
- **Pitch deck.** The story in a few slides, at `/static/deck/index.html`.

Every view shows the exact Cypher sent to Relate, its parameters, its row count and how long it took. No magic, just queries.

<br clear="right">

## Why a graph, and how Relate is used

The question is a path: *recall, to the plant printed on the pack, back out to everything else made there, and over to their own recalls, brands and countries*. In tables that is four or five joins and a self-join on recalls; in a graph it is the shape of the query. Each new lead (time, country, allergen, score) is one more pattern or one more `WHERE` on the same path, not a new pipeline.

- **Mode: one embedded file.** `store/sameplant.rl` is built locally by `build.py` (about 70 s, 98 MB). The app opens it in-process with the `relate` Python package: no database server, offline, queries in milliseconds. The same file can be copied, versioned, attached to an investigation, or served to an AI agent over MCP.
- **Cypher everywhere.** Every data route of `app.py` (`/api/...`) is one or a few Cypher queries; the answer carries them (`queries`: Cypher, parameters, milliseconds, rows) and the UI prints them under each view.
- **The data model:**

```
(:Product {code, name, image, category, nutriscore, nova, greenscore, allergens, traces, has_allergen_info})
(:Plant {code, country, kind, n_products, n_brands, n_families, n_countries, n_recalls})
(:Recall {id, date, title, reason, risk, brand, health_mark, url, distributors, n_siblings})

(:Product)-[:MADE_AT]->(:Plant)                     health mark or packager code, from Open Food Facts
(:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(:BrandFamily)
(:Product)-[:SOLD_IN]->(:Country)
(:Recall)-[:RECALLS]->(:Product)                    by barcode
(:Recall)-[:AT_PLANT]->(:Plant)                     by the health mark printed in the notice
(:AgentRun)-[:RAN]->(:AgentQuery)                   agent memory, written back after each run
(:AgentRun)-[:ABOUT]->(:Recall | :Plant | :Product)
```

The schema the agent reads is in [agent_schema.json](agent_schema.json).

Three real queries from [app.py](app.py).

**Sister products of a recall**, with their status (before, later, check). `$asof` and `$country` are the two filters; `null` means "no filter":

```cypher
MATCH (r:Recall {id: $id})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(other:Product)
WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(other) }
  AND ($country IS NULL OR EXISTS { MATCH (other)-[:SOLD_IN]->(c:Country) WHERE c.name = $country OR c.code = $country })
OPTIONAL MATCH (other)<-[:RECALLS]-(r2:Recall)
WHERE $asof IS NULL OR r2.date <= $asof
WITH r, pl, other, collect(DISTINCT r2.id) AS own_recalls, collect(DISTINCT r2.url) AS own_urls,
     collect(DISTINCT CASE WHEN r2 IS NULL THEN NULL ELSE {id: r2.id, date: r2.date, url: r2.url} END) AS own
OPTIONAL MATCH (other)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
WITH r, pl, other, own_recalls, own_urls, own, collect(DISTINCT f.name) AS brands
OPTIONAL MATCH (other)-[:SOLD_IN]->(c:Country)
WITH r, pl, other, own_recalls, own_urls, own, brands, collect(DISTINCT c.name) AS sold_in
RETURN pl.code AS plant, other.code AS code, other.name AS name, other.image AS image, brands, sold_in,
       other.nutriscore AS nutriscore, other.nova AS nova, other.greenscore AS greenscore,
       own_recalls, own_urls, own,
       CASE WHEN size([x IN own WHERE x.date <= r.date]) > 0 THEN 'before'
            WHEN size(own) > 0 THEN 'later' ELSE 'check' END AS status
ORDER BY size(own_recalls) DESC, size(sold_in) DESC, CASE WHEN other.image = '' THEN 1 ELSE 0 END LIMIT 200
```

**Shared-plant allergens**: for an undeclared-allergen recall, the other products of the plant that already list one of the allergens named in the notice (`$found`, for example `["eggs", "mustard"]`):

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

**Why this product?**: the path itself, one row, every link a fact you can check:

```cypher
MATCH (r:Recall {id: $id})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(o:Product {code: $code})
OPTIONAL MATCH (o)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
OPTIONAL MATCH (o)-[:SOLD_IN]->(c:Country)
RETURN r.id AS recall, r.date AS date, r.title AS title, r.brand AS recall_brand, r.health_mark AS printed_mark,
       r.url AS url, pl.code AS plant, pl.country AS plant_country, pl.n_products AS plant_products,
       o.code AS code, o.name AS name, o.image AS image, o.nutriscore AS nutriscore, o.nova AS nova,
       o.greenscore AS greenscore, o.allergens AS allergens, o.traces AS traces, o.has_allergen_info AS has_allergen_info,
       collect(DISTINCT f.name) AS brands, collect(DISTINCT c.name) AS sold_in
```

## Quick start

Prerequisites: Python 3.10 or later (tested with 3.14), about 1.2 GB of free memory for the build. No database server, no API key.

```bash
git clone https://github.com/MisterBD/same-plant.git && cd same-plant
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt     # relate-db, fastapi, uvicorn
export RELATE_TELEMETRY=0
python build.py                     # builds store/sameplant.rl from data/extract/ (about 70 s)
./run.sh                            # http://127.0.0.1:8000 (PORT=... to change it)
```

`python build.py` ends with:

```
scores merged: 160716
  Product: 160710 in 19.9s
  ...
{"extract": "off-plants-extract-v2.tsv.gz", "nodes": 226039, "relationships": 549186, "size_mb": 97.8, "build_seconds": 67.2, "products": 160710, "plants": 18959, "brands": 20551, "families": 20118, "countries": 128, "recalls": 5573}
```

Then, in another terminal:

```bash
curl -s http://127.0.0.1:8000/api/recall/17265 | python3 -c "import json,sys; print(json.load(sys.stdin)['data']['sibling_totals'])"
# {'total': 142, 'with_own': 15, 'before': 7, 'later': 8, 'to_check': 127}
curl -s http://127.0.0.1:8000/api/allergens/backtest | python3 -c "import json,sys; d=json.load(sys.stdin)['data']; print(d['tested'], d['hits'], d['share'], d['baseline'])"
# 73 58 0.795 0.438
```

Open http://127.0.0.1:8000 for the app. The Galaxy is at `/static/galaxy/index.html` (try `#focus=nestle`), the agent at `/static/agent/index.html`, the deck at `/static/deck/index.html`.

<p align="center"><img src="docs/screenshots/home.png" alt="Home page of Same Plant: Every recall has sister products. 160,710 products from Open Food Facts, 18,959 plants behind them, 20,118 brand families, 128 countries." width="900"></p>

### Check the numbers

`scripts/verify.py` checks three results of the Morbier case, prints the Cypher behind each, and exits with 0 when they hold. It runs on the small example store that ships with the repository (no build needed), and on the full store:

```bash
python scripts/verify.py                         # examples/morbier.rl
python scripts/verify.py store/sameplant.rl      # the full store, once built (stop the app first: an open store is locked)
```

```
PASS Recall 17265 (Morbier, 29 Jan 2025) names plant FR-25-155-001 by its health mark
PASS The same plant makes 142 other products in Open Food Facts (its sister products)
PASS 15 sister products have a recall of their own: 7 on or before 29 Jan 2025, 8 only after it
All checks passed.
```

(Output shortened: each check also prints its Cypher, the expected values and the values found.)

### The agent (optional)

The agent needs the Relate CLI (`relate` on your `PATH`, or `RELATE_BIN=/path/to/relate`) and, in the default mode, an OpenRouter key:

```bash
curl -sSfL https://relatedb.ai/install.sh | bash   # official Relate installer, puts relate in ~/.local/bin
export OPENROUTER_API_KEY=...                     # or OPENROUTER_API_KEY_FILE=/path/to/key (chmod 600)
./run.sh                                          # agent with OpenRouter (OPENROUTER_MODEL, default deepseek/deepseek-v4.1-flash)
AGENT_PROVIDER=claude ./run.sh                    # agent with Claude Code + Relate MCP (CLAUDE_BIN, default: claude)
./run_public.sh                                   # public agent API only, http://127.0.0.1:8001/api/agent/
```

Without a key, the app runs the same and the agent page replays recorded runs. All settings are environment variables, listed in [docs/AGENT-API.md](docs/AGENT-API.md).

## Plug the graph into any MCP client

The Relate CLI serves the same file as an MCP server, read-only. It exposes two tools: `get_schema`, and `read_cypher` (arguments `statement` and optional `parameters`). Any write is refused ("Only MATCH queries are allowed for read-query").

```bash
relate serve --database examples/morbier.rl --read-only --mcp stdio      # the small example, nothing to build
relate serve --database store/sameplant.rl --read-only --mcp stdio       # the full graph, after python build.py
```

A store that the app has open is locked: stop the app, or serve a copy of the file.

For an MCP client that starts servers itself (Claude Desktop, Claude Code, Cursor and others), with an absolute path:

```json
{
  "mcpServers": {
    "same-plant": {
      "command": "relate",
      "args": ["serve", "--database", "/path/to/same-plant/examples/morbier.rl", "--read-only", "--mcp", "stdio"],
      "env": {"RELATE_TELEMETRY": "0"}
    }
  }
}
```

Then ask it, for example: "Use read_cypher: which plant does recall 17265 name, and how many other products does that plant make?" (answer: `FR-25-155-001`, 142).

`--mcp 8765` serves the streamable HTTP transport on 127.0.0.1:8765 instead, with basic auth: Relate generates a token next to the store (`*.auth-token`, git-ignored).

### Public endpoint (no install)

During the contest (until 18 December 2026), the full graph is also served read-only over streamable HTTP, with no account and no key:

```
https://f932c460-880c-4579-b63a-57c8745766cf.pub.instances.scw.cloud/mcp
```

```bash
claude mcp add --transport http same-plant https://f932c460-880c-4579-b63a-57c8745766cf.pub.instances.scw.cloud/mcp      # Claude Code
```

In the Claude app (web or desktop): Settings > Connectors > Add custom connector, then paste the URL. For Cursor and other clients: `{"mcpServers": {"same-plant": {"url": "https://f932c460-880c-4579-b63a-57c8745766cf.pub.instances.scw.cloud/mcp"}}}`.

It runs on a small dedicated VM, apart from everything else: `relate serve --read-only --safe` (every read needs a `LIMIT` or an aggregate), 5 seconds per query, 32 connections, writes refused.

## Data and licences

| Source | Used for | Licence |
|---|---|---|
| [Open Food Facts](https://world.openfoodfacts.org/) | products, plant codes, brands, countries, Nutri-Score, NOVA, Green-Score, allergens | ODbL 1.0 (database), DbCL (contents), product images CC BY-SA |
| [RappelConso](https://rappel.conso.gouv.fr/) | official French recall notices, lots and sale periods | Licence Ouverte 2.0 (Etalab) |
| Brand logos | Galaxy, Who really makes it?, product cards | Wikimedia Commons via Wikidata, and the brands' own websites; trademarks belong to their owners, logos only identify the brands |

Coverage over the 160,710 products: Nutri-Score 76%, NOVA 60%, Green-Score 63%, allergen data 21%. Extract dates, sizes, how plant codes are read and how to rebuild every side file: [DATA.md](DATA.md). Logo sources and licences, file by file: [static/assets/logos/logos.json](static/assets/logos/logos.json) and [static/assets/CREDITS.md](static/assets/CREDITS.md). Brand names appear as data only: none of these brands is involved in this project or endorses it.

## Limits

I would rather you read this section than overclaim on my behalf.

- **Same plant does not mean affected.** A sister product shares the plant, not necessarily the line, the recipe or the batch. It is a list of things to check, not a list of things to throw away. Always read the lot numbers and dates on each official notice.
- **A plant code can be a repacking site**, not the original maker.
- **Open Food Facts is contributor data**, and the extract is a December 2026 snapshot, not the state on each recall date. A link in the graph today may not have existed on the day of a past recall. The "as of" filter applies to recall notices, not to Open Food Facts.
- **The allergen backtest is a lead, not a prediction.** It uses today's allergen data on the other products, read from Open Food Facts, not what was known on the recall day. Allergen data exists for 21% of the products only, and allergens are read from the French notice text by simple patterns. 79% against 44% says "start with the products that handle the allergen", nothing more.
- Only French recalls (RappelConso) for now, and only the notices that carry a health mark or a barcode can be linked.

## What's next

- One Relate file per recall investigation, including `relate pull` from a Neo4j database.
- A browser version on Relate WASM, so the online demo can run live queries too.
- UK FSA and other European recall feeds.
- A recall-triage agent that asks a human before notifying anyone.

## AI usage

Built with AI coding agents (Claude Code), under human direction. The illustrations were generated with GPT Image 2 and Nano Banana; they show no real brand, logo or plant number (the code on the oval card is the fictional `FR 00.000.000 CE`). Data and numbers come from the open datasets above, computed by the code in this repository, and the screenshots are captures of the app running on the real data (`python scripts/screenshots.py http://127.0.0.1:8000` makes them again). Product photos come from Open Food Facts (CC BY-SA). The design notes are in [docs/PALETTE-V4.md](docs/PALETTE-V4.md).

## Licence

Code: MIT (see [LICENSE](LICENSE)). Derived data: ODbL (see [DATA.md](DATA.md)).

---

<p align="center">
  Thanks to the thousands of <a href="https://world.openfoodfacts.org/">Open Food Facts</a> contributors who photograph labels nobody else reads,<br>
  to the <a href="https://rappel.conso.gouv.fr/">RappelConso</a> team for publishing recalls as open data,<br>
  and to the Neo4j and AI Tinkerers Paris teams for a very good afternoon.
</p>

<p align="center"><sub>Made in Paris.</sub></p>
