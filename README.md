<p align="center">
  <a href="https://whopakit.org">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.svg">
      <img src="docs/logo.svg" alt="Whopakit" width="300">
    </picture>
  </a>
</p>

<h1 align="center">Whopakit (who packs it?)</h1>

<p align="center"><b>Scan a food barcode: is it recalled, which EU plant really packed it, and what else comes out of that plant under other brands.<br>One Relate file links 160,710 products, 18,959 plants and 5,573 official recalls.</b></p>

<p align="center">
  <a href="https://github.com/MisterBD/whopakit/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/MisterBD/whopakit/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://github.com/MisterBD/whopakit/actions/workflows/daily-check.yml"><img alt="Daily data check" src="https://github.com/MisterBD/whopakit/actions/workflows/daily-check.yml/badge.svg"></a>
  <img alt="Relate 1.5.0" src="https://img.shields.io/badge/Relate-1.5.0-4C7DFF">
  <img alt="Mode: single file" src="https://img.shields.io/badge/mode-single%20file-3F5E45">
  <img alt="8 languages" src="https://img.shields.io/badge/languages-8-8FB08F">
  <img alt="License MIT" src="https://img.shields.io/badge/license-MIT-C9654C">
</p>

<h3 align="center">Live app: <a href="https://whopakit.org">https://whopakit.org</a></h3>
<p align="center"><sub>Also at <a href="https://same-plant.vercel.app">same-plant.vercel.app</a>. API and MCP: <code>https://mcp.whopakit.org</code></sub></p>

<p align="center">
  <a href="#try-it-in-60-seconds">Try it in 60 seconds</a> ·
  <a href="docs/JUDGES.md">Judges: 5-minute path</a> ·
  <a href="#where-each-criterion-is-answered">Each criterion</a> ·
  <a href="#how-relate-is-used-and-why-a-single-file">How Relate is used</a> ·
  <a href="#setup-in-5-minutes">Setup</a> ·
  <a href="#mcp-plug-your-own-ai-into-the-graph">MCP</a> ·
  <a href="#graph-versus-web-search-benchmark">Graph vs web benchmark</a> ·
  <a href="#what-was-checked">What was checked</a> ·
  <a href="#limits">Limits</a>
</p>

---

Every food of animal origin sold in the EU carries a small oval **health mark**, for example `FR 25.155.001 CE`: the approval number of the plant that packed it. One plant often packs for national brands, several supermarket own labels and many countries. A recall notice names one product and one brand, but it often prints that mark too.

Whopakit follows the mark. From a barcode or a recall, it walks to the plant, then back out to every other product made there (its **sister products**), their brands, the countries they are sold in, their own recalls (before or after this one), their scores, additives and allergens. It is a graph question, so it lives in a graph: one [Relate](https://relatedb.ai) file, queried in-process by the app, by the CLI, by the tests and by any AI client over MCP.

**Same plant does not mean affected.** It means "look here next".

> **Measured:** with these graph tools (MCP), GPT-6.2 answers 24 of 25 food questions right; with web search only, 13 of 25 (and 2 of 12 when the answer needs a join or a count). [Benchmark](#graph-versus-web-search-benchmark).

<p align="center">
  <img src="docs/screenshots/cascade.gif" alt="Replay of a real recall cascade: plant FR 79.299.001 sits in the middle of its 36 brand families; from 9 to 21 September 2022 the recalled brands turn red, day by day, while the official notices scroll on the right." width="900">
</p>
<p align="center"><sub>A real cascade, replayed day by day: plant FR 79.299.001, September 2022, 21 notices, 14 brands in 12 days.</sub></p>

## Try it in 60 seconds

No install, no account, no key. Each step is one link (on a phone, the app installs as a PWA, with a Scan shortcut).

1. **Scan, or open a product page.** [Lidl Morbier, barcode 3760074963249](https://whopakit.org/#/product/3760074963249): recalled twice in February 2025, packed at plant `FR-25-155-001` (official name and town from the national list), **141 sister products** from the same plant under other brands, Nutri-Score, NOVA, additives with their sources, and our own score (42, C). On a phone: [open the scanner](https://whopakit.org/#/scan) and point it at any EU food barcode.
2. **Open a recall.** [Recall 17265, a Morbier recalled on 29 January 2025](https://whopakit.org/#/recall/17265): **142 sister products**. **7** already had a recall of their own (before), **8** got one in the next three weeks (later), **127** were never named (check first). Switch "as of" to 29 January 2025 to see the list as it stood that day: 7 before, 135 to check.
3. **Ask why.** [Why is this Morbier on the list?](https://whopakit.org/#/why/17265/3760074963249): the path recall, health mark, plant, product, then its own two notices, kept apart, 21 and 22 days after the first one, with their lot numbers.
4. **Check a whole range (quality teams).** [Assortment check](https://whopakit.org/#/assortment?recall=17265), then "Load the demo" and "Check my range": 5 barcodes against recall 17265 give 3 recalled, 1 with no notice, 1 not in the graph, with a CSV export. Plain Cypher, no AI.
5. **Run Relate in your browser.** [The playground](https://whopakit.org/static/play/index.html) loads Relate's WebAssembly build (relate-wasm 1.6.0, in a Web Worker) and a 45-plant slice of the graph (about 15,000 nodes) into the tab: six ready Cypher questions, results as a table or a graph, no server involved. The answers match the full store for the first five.
6. **Ask with your own AI.** In Claude Code: `claude mcp add --transport http whopakit https://mcp.whopakit.org/tools/mcp`, then ask "Is barcode 3760074963249 recalled, and what else comes out of its plant?". [More below](#mcp-plug-your-own-ai-into-the-graph).

The same answers as JSON, each with the Cypher that produced it:

```bash
API=https://mcp.whopakit.org
curl -s $API/api/recall/17265 | python3 -c "import json,sys; print(json.load(sys.stdin)['data']['sibling_totals'])"
# {'total': 142, 'with_own': 15, 'before': 7, 'later': 8, 'to_check': 127}
curl -s $API/api/product/3760074963249 | python3 -c "import json,sys; d=json.load(sys.stdin)['data']; print([r['id'] for r in d['own_recalls']], d['plants'][0]['code'], d['sister_total'])"
# ['17495', '17473'] FR-25-155-001 141
```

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
    <td><a href="docs/screenshots/plant-FR-25-155-001-scores.png"><img src="docs/screenshots/plant-FR-25-155-001-scores.png" alt="Score profile of plant FR-25-155-001: 102 of 108 graded products are Nutri-Score D, 48 of 72 are NOVA 3; milk is the allergen handled there."></a></td>
    <td><a href="docs/screenshots/agent.png"><img src="docs/screenshots/agent.png" alt="Ask the agent: a recorded run on recall 17265, with each Cypher query the agent wrote, its row count and run time, the answer citing recall ids, plant codes and barcodes, and the agent memory read back from the graph."></a></td>
  </tr>
  <tr>
    <td align="center"><sub>From the recall to its sister products</sub></td>
    <td align="center"><sub>Plant score profile</sub></td>
    <td align="center"><sub>Ask the agent (replay of a real run)</sub></td>
  </tr>
  <tr>
    <td><a href="docs/screenshots/product-3760074963249.png"><img src="docs/screenshots/product-3760074963249.png" alt="Product page after a scan: the Lidl Morbier was recalled on 20 February 2025, lots and sale dates, then the plant SA PERRIN VERMOT in Cleron and its sister products."></a></td>
    <td><a href="docs/screenshots/assortment-17265.png"><img src="docs/screenshots/assortment-17265.png" alt="Assortment check for a quality team: five barcodes checked against recall 17265, each with an action: recalled, same plant as this recall, no notice found, unknown."></a></td>
    <td></td>
  </tr>
  <tr>
    <td align="center"><sub>Product page after a scan</sub></td>
    <td align="center"><sub>Assortment check for quality teams</sub></td>
    <td></td>
  </tr>
</table>

## Where each criterion is answered

| Criterion (weight) | Where to look | Rerun it |
|---|---|---|
| **Relate and connected context** (30) | [How Relate is used](#how-relate-is-used-and-why-a-single-file): one `.rl` file, 8 labels, 8 relationship types, every API answer carries its Cypher (`queries`). The core question is a path: recall `AT_PLANT` plant `<-MADE_AT-` product `<-RECALLS-` recall. Relate's own MCP server and CLI serve the same file; the agent writes its memory back into it. [Benchmark](#graph-versus-web-search-benchmark): an AI with these graph tools answers 24/25 questions right, 13/25 with web search only. | `python scripts/verify.py` (3 Cypher checks on the committed example, the CLI command in [docs/JUDGES.md](docs/JUDGES.md)) |
| **Functionality and completeness** (25) | [Try it in 60 seconds](#try-it-in-60-seconds): scan, product page, recall check with as-of and country filters, why this product, assortment check with CSV, plant profile, cascade replay, Galaxy, agent, 8 languages, installable PWA, 2 MCP servers. 34 tests in CI on the committed example store. | `python -m pytest` ([tests/](tests)) |
| **Usefulness** (20) | [What was checked](#what-was-checked): 8 of the Morbier's sister products were recalled in the 3 weeks after it; for 78 of 92 undeclared-allergen recalls (85%), another product of the plant already listed the allergen (74% for plants of the same size, 47% for a random plant); a daily job compares new official notices with the graph. Built for quality teams, inspectors, journalists and shoppers. | `curl $API/api/allergens/backtest`, `python scripts/daily_check.py` |
| **Documentation and reproducibility** (15) | This README, [docs/JUDGES.md](docs/JUDGES.md), [DATA.md](DATA.md) (every source, licence and side file), [AGENTS.md](AGENTS.md), CI on every push, the full store as a [release asset with its sha256](https://github.com/MisterBD/whopakit/releases/tag/v1.0.0-hackathon), and the store rebuilt from the committed extracts by `python build.py`. A plain-Python recount without Relate agrees with the Cypher on all 4,555 recalls that name a plant. | `./scripts/fetch_store.sh`, `python scripts/crosscheck.py store/sameplant.rl` |
| **Creativity** (10) | The join key is printed on the pack: a 2-hop question nobody answers today. Time travel ("as of" a date), shared-plant allergens, a cascade replay, an agent that remembers in the graph, and tools that let any chat assistant answer "who packs it?" | [MCP](#mcp-plug-your-own-ai-into-the-graph) |

## What was checked

All numbers below were re-run on 9 December 2026 against the store in the [release](https://github.com/MisterBD/whopakit/releases/tag/v1.0.0-hackathon) (sha256 `549dfbd9...04f1`) and the live API, with the commands given.

- **The graph.** 226,478 nodes and 707,065 relationships: 160,710 products, 18,959 plants (14,508 EU approved plants and 4,451 French packager codes), 20,551 brands in 20,118 brand families, 128 countries, 5,573 recalls, 407 additives and 32 scientific or regulatory sources. Same counts from `GET /api/stats` on the live API and from the release file.
- **The demo case, three ways.** Recall 17265 names plant `FR-25-155-001`; the plant makes 142 other products; 15 of them have a recall of their own, 7 on or before 29 January 2025 and 8 only after. `scripts/verify.py` checks it with Cypher on the committed example and on the full store; `GET /api/recall/17265` gives the same totals live; Relate's MCP server (`read_cypher`) gives the same 142.
- **An independent recount, without Relate.** `scripts/crosscheck.py` rebuilds the sister lists of every recall from the raw files in plain Python (only the health mark parser is shared with the build) and compares them with the app's Cypher: **4,555 of 4,555 recalls that name a plant agree**, 287,830 sister products compared. CI runs it on the example store (29 of 29).
- **Rebuilt from scratch.** In a fresh clone, `python build.py` on the committed extracts gives the same 226,478 nodes and 707,065 relationships, and `verify.py` and `crosscheck.py` pass on the rebuilt file.
- **Recall links.** 4,555 recalls are tied to a plant by the health mark printed in the notice, 2,162 to a product by barcode. 4,548 recalls have at least one sister product.
- **Shared-plant allergens, backtested.** Of the 92 "undeclared allergen" recalls tied to a plant whose other products have allergen data, 78 (84.8%) had another product of the same plant that already listed the allergen in Open Food Facts. Baselines: 74.2% for plants with about as many products with allergen data, 46.7% for a plant picked at random. `GET /api/allergens/backtest`.
- **Official plant names.** 9,468 plants carry their official name or town from the national lists of approved establishments (France: Ministry of Agriculture; other countries: national lists and the EU TRACES directory). 561 of them are shown by town only, because the operator is a person.
- **Additives and our score.** 101,821 products have an ingredient list in Open Food Facts, 157,668 `CONTAINS` links to 407 additives; each additive's risk level (286 none known, 65 limited, 43 moderate, 13 high) points to its sources through `EVIDENCE` links; 99,834 products get our score (at least 2 of its 3 parts known).
- **Fresh data, every morning.** [daily-check.yml](.github/workflows/daily-check.yml) asks the RappelConso open data API for notices published since the store was built (8 December 2026, 15:32 UTC) and counts those that carry the health mark of a plant in the graph or a barcode in the graph. On 9 December 2026 at 11:50 UTC: 7 new notices, 2 of them food notices with a health mark, and 1 notice the graph can already link (two of its barcodes are in it). It never fails on a source outage.
- **Read-only, really.** Relate's public MCP refuses `CREATE` ("Only MATCH queries are allowed for read-query") and, in safe mode, any unbounded read; the agent's Cypher guard refuses writes before they run.

## How Relate is used, and why a single file

**Mode: single file.** The whole graph is one Relate store, `store/sameplant.rl` (115 MB, opened in-process by the `relate` Python package). It is not committed (too big for git): get it with `./scripts/fetch_store.sh` (the [release asset](https://github.com/MisterBD/whopakit/releases/tag/v1.0.0-hackathon), 36 MB gzipped, sha256 checked) or rebuild it from the committed extracts with `python build.py`. A 446 KB cut of it, [examples/morbier.rl](examples/morbier.rl) (one plant, its 142 products, 29 recalls), is committed and is what CI and the tests run on.

**Why a single file, and not a server.**

- **Portable.** The graph is a file you can copy, attach to an investigation, version as a release, or hand to a colleague. No database to install or keep running.
- **Inspectable.** `relate --database examples/morbier.rl --read-only "MATCH ..."` answers from the shell; the same file opens in the app, the tests and an MCP client.
- **Offline and fast.** The app opens it in-process: no network hop, queries in milliseconds, nothing to secure but a read-only file.
- **One file, every surface.** The web app (Python, embedded), the Relate CLI (the agent's `read_cypher`), Relate's MCP server (`relate serve --mcp --read-only`) and the test suite all read the same bytes. What a judge checks is what the app serves.

**The data model** ([agent_schema.json](agent_schema.json) is the version the agent reads):

| Node | Count | Key properties |
|---|---|---|
| `Product` | 160,710 | `code` (barcode), `name`, `nutriscore`, `nova`, `greenscore`, `allergens`, `traces`, `additive_codes`, `our_score` |
| `Plant` | 18,959 | `code` (for example `FR-25-155-001`), `country`, `kind` (approved or packager), `name`, `town`, `n_products`, `n_recalls` |
| `Brand`, `BrandFamily` | 20,551, 20,118 | `key`, `name` (own labels grouped under their retailer) |
| `Country` | 128 | `code`, `name` |
| `Recall` | 5,573 | `id`, `date`, `title`, `reason`, `risk`, `health_mark` (as printed), `url` (official notice) |
| `Additive`, `Source` | 407, 32 | E-number, risk level and reasons; source title, year, DOI or URL, finding |

| Relationship | Count | Meaning |
|---|---|---|
| `(:Product)-[:MADE_AT]->(:Plant)` | 180,826 | health mark or packager code on the pack (Open Food Facts) |
| `(:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(:BrandFamily)` | 161,152 and 20,551 | brands, own labels under their retailer |
| `(:Product)-[:SOLD_IN]->(:Country)` | 179,504 | countries where the product is sold |
| `(:Recall)-[:AT_PLANT]->(:Plant)` | 4,569 | health mark printed in the notice |
| `(:Recall)-[:RECALLS]->(:Product)` | 2,584 | barcode in the notice |
| `(:Product)-[:CONTAINS]->(:Additive)-[:EVIDENCE]->(:Source)` | 157,668 and 211 | additives, and the sources behind each risk level |
| `(:AgentRun)-[:RAN]->(:AgentQuery)`, `(:AgentRun)-[:ABOUT]->(...)` | written at run time | the agent's memory, written back after each run |

**Three real queries from [app.py](app.py).** Every data route is one or a few Cypher queries, and every answer returns them (`queries`: Cypher, parameters, milliseconds, rows); the interface prints them under each view.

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

**Relate features used:** the embedded Python client (`relate-db`, one thread owns the connection), uniqueness constraints and a full-text index (`db.index.fulltext.queryNodes` for product search), `EXISTS { }` subqueries and pattern predicates, read-only opens (`read_only=True` in scripts, `--read-only` for the CLI and MCP), the MCP server (`relate serve --mcp`, in safe mode on the public endpoint) and the CLI as the agent's only tool runner. Why a graph and not SQL: the question is a path whose next hop changes with each lead (time, country, allergen, additive, brand family); each lead is one more pattern or one more `WHERE` on the same path, not a new pipeline.

## Setup in 5 minutes

Python 3.10 or later (CI runs 3.12; also run on 3.14), `curl`, `gunzip`. No database server, no API key.

```bash
git clone https://github.com/MisterBD/whopakit.git && cd whopakit
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt            # relate-db 1.5.0, fastapi, uvicorn
./scripts/fetch_store.sh                   # store/sameplant.rl: 36 MB download, sha256 checked
python scripts/verify.py store/sameplant.rl
./run.sh                                   # http://127.0.0.1:8000 (PORT=... to change it)
```

`fetch_store.sh` ends with `OK: store/sameplant.rl (103M, sha256 549dfbd9...)`; `verify.py` prints three `PASS` lines and `All checks passed.` While the repository is private, the download goes through the GitHub CLI (`gh auth login` first).

**Or rebuild the store from the committed extracts** instead of downloading it (measured in a fresh clone: 2 min 24 s, 1.6 GB of memory at peak): `python build.py`. It reads `data/extract/` (Open Food Facts and RappelConso extracts) and `data/*.json` (additives, plant names), and ends with the same counts: `"nodes": 226478, "relationships": 707065`.

**Tests** (they run on a copy of the committed example store, no download needed):

```bash
pip install -r requirements-dev.txt
python -m pytest                             # 34 passed
python scripts/crosscheck.py examples/morbier.rl   # 29 of 29 recalls agree with the plain-Python recount
```

**Where the persistent store lives:** `store/sameplant.rl` (git-ignored), next to `store/build-meta.json`. The app opens it read-write because the agent writes its memory there (`(:AgentRun)` nodes); the agent itself queries a read-only copy, `store/agent-ro.rl`, made on first start. `SP_STORE=/path/to/file.rl ./run.sh` runs the app on another file, for example `examples/morbier.rl` (use a copy: the app keeps it open).

**Optional:** the live agent needs the [Relate CLI](https://relatedb.ai) (`curl -sSfL https://relatedb.ai/install.sh | bash`) and an OpenRouter key (`OPENROUTER_API_KEY`), or Claude Code (`AGENT_PROVIDER=claude ./run.sh`). Without them, the agent page replays recorded runs. Settings: [docs/AGENT-API.md](docs/AGENT-API.md).

## MCP: plug your own AI into the graph

Two public endpoints, read-only, no account and no key (streamable HTTP), served from a small dedicated VM during the contest:

| Endpoint | Server | Tools | For |
|---|---|---|---|
| `https://mcp.whopakit.org/tools/mcp` | Whopakit food tools ([mcp_tools.py](mcp_tools.py)) | `check_barcode`, `recall_sister_products`, `plant_profile`, `why_on_list`, `search`, `allergen_backtest` | a chat assistant answering shoppers and quality teams; each answer includes the Cypher behind it |
| `https://mcp.whopakit.org/mcp` | Relate's own MCP server (`relate serve --read-only --safe`) | `get_schema`, `read_cypher` | an agent writing its own Cypher on the full graph (every read needs a `LIMIT` or an aggregate) |

**Claude Code:**

```bash
claude mcp add --transport http whopakit https://mcp.whopakit.org/tools/mcp
claude mcp add --transport http whopakit-graph https://mcp.whopakit.org/mcp
```

**Claude app (web or desktop):** Settings, Connectors, Add custom connector, give it a name (Whopakit), paste the `/tools/mcp` URL, Add. In a new chat, enable it from the tools menu and ask: "Is barcode 3760074963249 recalled? Which plant packed it, and what else comes out of that plant?"

**Other clients (Cursor and others):** `{"mcpServers": {"whopakit": {"url": "https://mcp.whopakit.org/tools/mcp"}}}`.

**Local, on your own copy of the file:**

```bash
relate serve --database examples/morbier.rl --read-only --mcp stdio          # Relate's MCP on the small example
claude mcp add whopakit-local -- relate serve --database "$PWD/store/sameplant.rl" --read-only --mcp stdio
# with ./run.sh running, the food tools are at http://127.0.0.1:8000/tools/mcp
```

A store the app has open is locked: stop the app, or serve a copy. `--mcp 8765` serves streamable HTTP on 127.0.0.1:8765 instead, with a token Relate writes next to the store (`*.auth-token`, git-ignored).

## Graph versus web search benchmark

Does an AI answer food questions better with this graph than with web search? Same model, same 25 questions a shopper, a quality team or a journalist would ask, two arms, graded automatically and strictly against the graph ([bench/RESULTS.md](bench/RESULTS.md), run on 9 December 2026).

| Model | Arm | Right | List and count questions | Single facts | "Don't know" | Confident wrong | Cost per question | Median latency |
|---|---|---|---|---|---|---|---|---|
| GPT-6.2 Sol | graph tools (MCP) | **24/25** | **11/12** | 13/13 | 0 | 1 | 0.012 USD | 4.3 s |
| GPT-6.2 Sol | web search | 13/25 | 2/12 | 11/13 | 7 | 5 | 0.042 USD | 13.9 s |
| Claude Sonnet 5.5 (6 questions) | graph tools (MCP) | 6/6 | 6/6 | | 0 | 0 | 0.045 USD | 7.3 s |
| Claude Sonnet 5.5 (6 questions) | web search | 2/6 | 2/6 | | 2 | 2 | 0.072 USD | 14.8 s |

- Web search does fine on one fact that sits on one public page (a recall date, a Nutri-Score). It fails as soon as the answer needs a join or a count across sources: how many products come from the plant a recall names, which of them were recalled later, which are sold in Germany, which list the recalled allergen. The graph answers those in one tool call, 3 times cheaper and 3 times faster.
- Our own pages were excluded from the web arm after a pilot run quoted this README's numbers back (contamination, kept as evidence in the report).
- The graph is not the world: the audit lists where the web found real facts the graph misses. One of them (Q20) exposed a real bug in how we read allergens from the Open Food Facts export; it is fixed (allergen data went from 21% to 49% of products).
- Rerun: `cd bench && OPENROUTER_API_KEY=... python3 run.py --force` (about 1.35 USD); `python3 questions.py --live` recomputes the ground truth against the public API.

## What it does

- **Scan** a barcode (camera, with `BarcodeDetector` or a fallback decoder) or type it: the product page says whether an official notice names it (barcode found in the lot lines of every RappelConso notice, including products outside the graph), which plant packed it, its other recalls, its sister products, scores, additives and the allergens handled in its plant.
- **Recall check**: every sister product of a recall, sorted into before, later and check, with an **as of** date (only the notices published by then count) and a **sold in** country filter, both plain Cypher parameters.
- **Why this product?**: the graph path from a recall to one product, link by link, then the product's own notices with lots, sale period and days before or after.
- **Assortment check** for quality teams: paste up to 500 barcodes, optionally against one recall: recalled, same plant as this recall, plant with other notices, no notice, unknown. CSV export.
- **Shared-plant allergens**: allergens handled elsewhere in the plant that the pack mentions neither as ingredient nor as a trace, and a backtest on official recalls.
- **Food scores and additives**: Nutri-Score, NOVA, Green-Score; each additive with its risk level and the sources behind it; our own transparent score (nutrition 50%, additives 30%, processing 20%, method shown with every score); a plant profile over everything made there.
- **Cascade replay**, **Who really makes it?** (plants ranked by brand families and countries), and the **Galaxy** (a WebGL map of the most connected plants, brand families and countries, with brand logos).
- **Ask the agent**: a question in plain language becomes read-only Cypher you watch go by; answers cite recall ids, plant codes and barcodes; each run is written back into the graph as memory. Local mode: Claude Code on Relate's MCP server; public mode: a small model through OpenRouter calling the Relate CLI, behind hard limits ([docs/AGENT-API.md](docs/AGENT-API.md)).
- **8 languages** (English, French, German, Spanish, Italian, Polish, Dutch, Portuguese), installable **PWA**, and a pitch deck at `/static/deck/index.html`.

## Data and licences

| Source | Used for | Licence |
|---|---|---|
| [Open Food Facts](https://world.openfoodfacts.org/) | products, health marks and packager codes, brands, countries, Nutri-Score, NOVA, Green-Score, allergens, ingredients, additives and their taxonomy | ODbL 1.0 (database), DbCL (contents), product images CC BY-SA |
| [RappelConso](https://rappel.conso.gouv.fr/) via [data.economie.gouv.fr](https://data.economie.gouv.fr/explore/dataset/rappelconso-v2-gtin-espaces/) | official French recall notices: barcodes, health marks, lots, sale periods | Licence Ouverte 2.0 (Etalab) |
| National lists of approved establishments ([France, DGAL](https://fichiers-publics.agriculture.gouv.fr/dgal/ListesOfficielles/)) and the EU TRACES directory, plus other national lists | official name and town of approved plants | public sector information, reused with attribution; operators who are natural persons are shown by town only |
| EFSA opinions, EU law, IARC and peer-reviewed studies | additive risk levels (32 sources, each opened and checked) | cited, linked, not copied |
| Brand logos | product cards, plant pages, Galaxy | Wikimedia Commons via Wikidata, and the brands' own websites; trademarks belong to their owners and only identify the brands ([CREDITS.md](static/assets/CREDITS.md), [logos.json](static/assets/logos/logos.json)) |

Extract dates, sizes, how health marks are read and how to rebuild every side file: [DATA.md](DATA.md). The derived database is shared under the ODbL. Brand names appear as data only: none of these brands is involved in this project or endorses it.

## Limits

- **Same plant does not mean affected.** A sister product shares the plant, not necessarily the line, the recipe or the batch. It is a list of things to check first, not a list of things to throw away. Always read the lot numbers and dates on each official notice.
- **A plant code can be a repacking or cutting site**, not the original maker.
- **Open Food Facts is contributor data**, a snapshot of 8 December 2026, not the state on each recall date. The "as of" filter applies to recall notices, not to Open Food Facts. 49% of the products have allergen data, 63% an ingredient list.
- **The allergen backtest is a lead, not a prediction.** It uses today's allergen data, and allergens are read from the French notice text by simple patterns.
- **Our score is ours.** It is built from public sources with a published method; it is not medical advice and not an official score. "None known" means no concern found in the sources we read.
- **Only French recalls** (RappelConso) for now, and only notices that print a health mark or a barcode can be linked. The store is not updated live: the daily check says how many new notices a rebuild would link.

## AI usage

Whopakit was built with AI coding agents (Claude Code) under human direction: a person set the goals, made the product and data decisions, and reviewed the results; agents wrote most of the code, tests and documentation. The illustrations were generated with GPT Image 2 and Nano Banana; they show no real brand, logo or plant number (the code on the oval card is the fictional `FR 00.000.000 CE`). The in-app agent uses a model through OpenRouter (DeepSeek by default) or Claude Code, only to write read-only Cypher; every number in the app and in this README comes from the open datasets above, computed by the code in this repository. Screenshots are captures of the app running on the real data (`python scripts/screenshots.py`).

## History

Formerly **Same Plant**: the first version took **2nd place at the AI Tinkerers x Neo4j hackathon in Paris on 8 December 2026**. This version, renamed Whopakit (who packs it?), is the entry for the **Relate by Neo4j** hackathon: barcode scan and product pages, official plant names, additives and our score, the assortment check, two MCP servers, the daily data check, the independent recount and the tests.

## License

Code: MIT ([LICENSE](LICENSE)). Derived data: ODbL, with the credits above.
