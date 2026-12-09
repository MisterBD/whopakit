<p align="center">
  <a href="https://whopakit.org">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.svg">
      <img src="docs/logo.svg" alt="Whopakit" width="300">
    </picture>
  </a>
</p>

<h1 align="center">Whopakit (who packs it?)</h1>

<p align="center"><b>Scan a food barcode: is it recalled, which EU plant really packed it, and what else comes out of that plant under other brands.</b><br>~160,000 products, ~19,000 plants and 11,500+ official recalls from 24 European countries: ~230,000 nodes and ~730,000 relationships in one Relate graph file.</p>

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
  <a href="#try-it-in-60-seconds">Try it</a> ·
  <a href="#recalls-from-24-european-countries">Europe</a> ·
  <a href="#two-backtests-on-official-recalls">Backtests</a> ·
  <a href="#how-relate-is-used-and-why-a-single-file">How Relate is used</a> ·
  <a href="#setup-in-5-minutes">Setup</a> ·
  <a href="#download-the-desktop-app">Desktop app</a> ·
  <a href="#mcp-plug-your-own-ai-into-the-graph">MCP</a> ·
  <a href="#graph-versus-web-search-benchmark">Benchmark</a> ·
  <a href="#the-data-in-numbers">Numbers</a> ·
  <a href="#limits">Limits</a> ·
  <a href="docs/JUDGES.md">5-minute check</a>
</p>

---

On 29 January 2025, a Morbier cheese was recalled in France: suspected E. coli. The official notice named one product and one brand. Almost as a footnote, it also printed the small oval mark from the pack: `FR 25.155.001 CE`.

You will find that oval on most packs of cheese, ham, yogurt or fish sold in the EU. It is the approval number of the plant that made or packed the food. So we followed it.

Behind that number is one plant, and it fills packs for **142 other products**: 24 brand families, from national brands to supermarket own labels, sold in 5 countries. 7 of them had already been recalled. **8 more were recalled within three weeks**, under other brands; one of them is a Morbier sold by Lidl. The other 127 were never named in any notice.

Whopakit does that walk for you. Scan a barcode or open a recall, and it shows the plant behind the pack and its **sister products** (same plant, other brands), with their own recalls, before or after, their scores, additives and allergens. **Same plant does not mean affected**: it means "look here next".

<p align="center">
  <img src="docs/screenshots/walkthrough.gif" alt="Walkthrough of the app: type the barcode of a Morbier, see that it was recalled twice in February 2025, the oval mark FR 25.155.001 CE naming its plant, 141 sister products with their brand logos, the plant as a graph of brand logos with the recalled ones in red, and the Cypher query behind it.">
</p>
<p align="center"><sub>15 seconds in the app, on the real data: scan, recall verdict, the plant behind the pack, its sister products, the graph, the Cypher.</sub></p>

> **Measured:** after a first recall at a plant, **about 3 in 10** plants get another notice within 90 days, against **fewer than 1 in 25** similar plants: about 8 times more often (about 4 times against plants that also had recalls before). [The backtests](#two-backtests-on-official-recalls).
>
> With these graph tools (MCP), GPT-6.2 answers **24 of 25** food questions right; with web search only, **13 of 25**, and 2 of 12 when the answer needs a join or a count. [The benchmark](#graph-versus-web-search-benchmark).

**How it works, in short**

- **One Relate file.** The whole graph (products, plants, brands, countries, recalls, additives and their sources) is one embedded [Relate](https://relatedb.ai) store, `store/sameplant.rl`. The web app, the JSON API, the Relate CLI, the tests and two MCP servers all read that same file. [Why a single file](#how-relate-is-used-and-why-a-single-file).
- **One path at the core.** `(:Recall)-[:AT_PLANT]->(:Plant)<-[:MADE_AT]-(:Product)<-[:RECALLS]-(:Recall)`, then brands, countries, dates, allergens and additives around it. Every API answer returns the Cypher it ran, and the app prints it under each view.
- **Checked, not claimed.** `scripts/verify.py` re-runs the story above with Cypher; 130 tests run in CI on a committed slice of the graph; an independent recount in plain Python, without Relate, agrees with the Cypher on every French recall that names a plant; two backtests run on years of official notices; a daily job compares new official notices with the graph. Each check, with its command and expected output: [docs/JUDGES.md](docs/JUDGES.md).
- **Open and official data only.** Open Food Facts (ODbL), the French recall notices of RappelConso (Licence Ouverte), the public notices of 23 other European food safety authorities, each under its own terms ([docs/EUROPE.md](docs/EUROPE.md)), and national lists of approved plants. No account, no key, nothing to install to try it.

## Try it in 60 seconds

Each step is one link (on a phone, the app installs as a PWA, with a Scan shortcut).

1. **Scan, or open a product page.** [Lidl Morbier, barcode 3760074963249](https://whopakit.org/#/product/3760074963249): recalled twice in February 2025, packed at plant `FR-25-155-001` (official name and town), **141 sister products** under other brands, Nutri-Score, NOVA, additives with their sources, our own score. On a phone: [open the scanner](https://whopakit.org/#/scan).
2. **Open a recall.** [Recall 17265, the Morbier of 29 January 2025](https://whopakit.org/#/recall/17265): **142 sister products**, 7 recalled before, 8 later, 127 to check. Set "as of" to 29 January 2025 to see the list as it stood that day: 7 before, 135 to check.
3. **Ask why.** [Why is this Morbier on the list?](https://whopakit.org/#/why/17265/3760074963249): the path recall, health mark, plant, product, then its own two notices, 21 and 22 days later, with their lot numbers.
4. **Check a whole range (quality teams).** [Assortment check](https://whopakit.org/#/assortment?recall=17265), "Load the demo", "Check my range": recalled, no notice, not in the graph, with a CSV export. Plain Cypher, no AI.
5. **Look across Europe.** [Recalls from 24 countries](https://whopakit.org/#/recalls?country=DE) (here Germany), each with its authority, its original title and an English one, and how it reaches the graph; a [brand page](https://whopakit.org/#/brand/lidl) with its plants and its recall record; [what happened next at the same plant](https://whopakit.org/#/allergens?casc), backtested.
6. **Run Relate in your browser.** [The playground](https://whopakit.org/static/play/index.html) loads Relate's WebAssembly build and opens the **whole graph** in the tab (232,430 nodes, 729,029 relationships): a 12 MB download on the first visit, kept in the browser's private file system (OPFS) and reopened from there (on a phone, a 45-plant slice first). Nine ready Cypher questions, results as a table or a graph, no server.
7. **Ask with your own AI.** In Claude Code: `claude mcp add --transport http whopakit https://mcp.whopakit.org/tools/mcp`, then ask "Is barcode 3760074963249 recalled, and what else comes out of its plant?". [More below](#mcp-plug-your-own-ai-into-the-graph).

The same answers as JSON, each with the Cypher that produced it:

```bash
API=https://mcp.whopakit.org
curl -s $API/api/recall/17265 | python3 -c "import json,sys; print(json.load(sys.stdin)['data']['sibling_totals'])"
# {'total': 142, 'with_own': 15, 'before': 7, 'later': 8, 'to_check': 127}
curl -s $API/api/product/3760074963249 | python3 -c "import json,sys; d=json.load(sys.stdin)['data']; print([r['id'] for r in d['own_recalls']], d['plants'][0]['code'], d['sister_total'])"
# ['17495', '17473'] FR-25-155-001 141
```

## What you can do with it

- **Scan** a barcode (camera, with `BarcodeDetector` or a fallback decoder) or type it. The product page says whether an official notice names it (the barcode is looked up in the lot lines of every RappelConso notice and of the European notices in the graph, including products outside the graph), which plant packed it, its other recalls, its sister products, scores, additives and the allergens handled in its plant.
- **Recall check**: every sister product of a recall, sorted into before, later and check, with an **as of** date (only the notices published by then count) and a **sold in** country filter, both plain Cypher parameters.
- **Why this product?**: the graph path from a recall to one product, link by link, then the product's own notices with lots, sale period and days before or after.
- **Assortment check** for quality teams: paste up to 500 barcodes, optionally against one recall: recalled, same plant as this recall, plant with other notices, no notice, unknown. CSV export.
- **Recalls from 24 European countries**: 11,524 official notices, French and from 23 other national authorities, filtered by country and by how they reach the graph: barcode, health mark, read on the pack photo, or brand name only (then no product and no plant is said to be concerned). [Recalls from 24 European countries](#recalls-from-24-european-countries).
- **Brand pages and recall record**: one page per brand family or supermarket own label: the plants that make its products, the other brands made there, its products' scores, and its French recall record (notices per 1,000 products sold in France, against the 40 families closest in size; not a safety rating). Notices from other countries are listed apart.
- **Multi-hop views**: on a plant page, the other plants that make products for the same independent brand families, with their recent notices (two `MATCH` clauses over `IN_FAMILY`, a few milliseconds on the full graph); "Why this product?" draws the shortest chain from a recall to any product over `AT_PLANT`, `RECALLS`, `MADE_AT`, `HAS_BRAND` and `IN_FAMILY` (`shortestPath`, up to 8 hops).
- **Shared-plant allergens**: allergens handled elsewhere in the plant that the pack mentions neither as an ingredient nor as a trace, with a backtest on official recalls (80 of 94).
- **What happened next**: on every recall, the plant's later notices, next to the cascade backtest ([below](#two-backtests-on-official-recalls)).
- **Food scores and additives**: Nutri-Score, NOVA, Green-Score; each additive with its risk level and the sources behind it; our own transparent score (nutrition 50%, additives 30%, processing 20%, method shown with every score); a plant profile over everything made there.
- **Cascade replay** (a plant's recalls, day by day), **Who really makes it?** (plants ranked by brand families and countries) and the **Galaxy** (a WebGL map of the most connected plants, brand families and countries, with brand logos).
- **Ask the agent**: a question in plain language becomes read-only Cypher you watch go by; answers cite recall ids, plant codes and barcodes; each run is written back into the graph as memory. Local mode: Claude Code on Relate's MCP server; public mode: a small model through OpenRouter calling the Relate CLI, behind hard limits ([docs/AGENT-API.md](docs/AGENT-API.md)).
- **The whole graph in your browser**: Relate's WebAssembly build opens all 232,430 nodes and 729,029 relationships in a tab, with no server ([static/play/](static/play/)); the store image is built ahead of time by the same engine in Node (`scripts/make_wasm_graph.py`, then `scripts/make_wasm_image.mjs`).
- **A desktop app** for macOS, Windows and Linux: the same app and the whole graph, offline ([below](#download-the-desktop-app)).
- **8 languages** (English, French, German, Spanish, Italian, Polish, Dutch, Portuguese), an installable **PWA**, and a pitch deck at `/static/deck/index.html`.

<table>
  <tr>
    <td width="33%"><a href="docs/screenshots/recall-17265.png"><img src="docs/screenshots/recall-17265.png" alt="Recall check for a Morbier recalled on 29 January 2025: 7 sister products already recalled by their own notice, 8 recalled later, 127 to check, with the as-of date and country filters."></a></td>
    <td width="33%"><a href="docs/screenshots/why-17265-3760074963249.png"><img src="docs/screenshots/why-17265-3760074963249.png" alt="Why this product? The recall prints health mark FR 25.155.001 CE, Open Food Facts lists the same plant code on a Morbier sold by Lidl, which got its own recall 21 days later."></a></td>
    <td width="33%"><a href="docs/screenshots/recall-23907-allergens.png"><img src="docs/screenshots/recall-23907-allergens.png" alt="Undeclared allergens card for a recall over eggs and mustard: in the same plant, 8 of 16 sister products with allergen data contain or may contain at least one of them."></a></td>
  </tr>
  <tr>
    <td align="center"><sub>Recall check: before, later, check</sub></td>
    <td align="center"><sub>Why this product?</sub></td>
    <td align="center"><sub>Shared-plant allergens</sub></td>
  </tr>
  <tr>
    <td><a href="docs/screenshots/product-3760074963249.png"><img src="docs/screenshots/product-3760074963249.png" alt="Product page after a scan: the Lidl Morbier was recalled on 20 February 2025, lots and sale dates, then the plant SA PERRIN VERMOT in Cleron and its sister products."></a></td>
    <td><a href="docs/screenshots/assortment-17265.png"><img src="docs/screenshots/assortment-17265.png" alt="Assortment check for a quality team: five barcodes checked against recall 17265, each with an action: recalled, same plant as this recall, no notice found, unknown."></a></td>
    <td><a href="docs/screenshots/agent.png"><img src="docs/screenshots/agent.png" alt="Ask the agent: a recorded run on recall 17265, with each Cypher query the agent wrote, its row count and run time, the answer citing recall ids, plant codes and barcodes, and the agent memory read back from the graph."></a></td>
  </tr>
  <tr>
    <td align="center"><sub>Product page after a scan</sub></td>
    <td align="center"><sub>Assortment check for quality teams</sub></td>
    <td align="center"><sub>Ask the agent (replay of a real run)</sub></td>
  </tr>
  <tr>
    <td><a href="docs/screenshots/recall-17265-graph.png"><img src="docs/screenshots/recall-17265-graph.png" alt="Graph from the recall to its sister products: the plant FR-25-155-001 in the middle, brand families around it, recalled brands in terracotta, countries on the rim."></a></td>
    <td><a href="docs/screenshots/plant-FR-25-155-001-scores.png"><img src="docs/screenshots/plant-FR-25-155-001-scores.png" alt="Score profile of plant FR-25-155-001: most graded products are Nutri-Score D and NOVA 3; milk is the allergen handled there."></a></td>
    <td></td>
  </tr>
  <tr>
    <td align="center"><sub>From the recall to its sister products</sub></td>
    <td align="center"><sub>Plant score profile</sub></td>
    <td></td>
  </tr>
</table>

## Recalls from 24 European countries

French notices (RappelConso) print the health mark and the barcodes in fields of their own. The food safety authorities of other European countries publish recalls too, each in its own format and language: Whopakit uses those of 25 countries, plus the EU's RASFF, and keeps every notice that reaches the graph. Each one is a `Recall` node `ISSUED_IN` its country, with its authority, its original title and, for 2,459 of them, an English one (machine translation).

| How a notice reaches the graph (`Recall.link`) | Notices | What it means, how sure |
|---|---|---|
| `barcode` (`RECALLS`) or `health_mark` (`AT_PLANT`), from the notice's own fields | 6,128 | that product is recalled; the plant's other products are sister products |
| `+photo`: the barcode or the oval mark read on the pack photo of the notice | 223 | the same; a mark is kept only when that plant is in the graph, and was read right on 44 of 50 photos checked by hand |
| `brand_name` (`NAMES_BRAND`): the notice only names a brand family | 5,155 | no product and no plant is said to be concerned; right for 323 of 330 notices checked by hand (97.9%) |
| `likely_product` (`LIKELY_PRODUCT`): a name match, with a score | 18 | a lead to check, never a recall |

8,206 French notices are in the graph (5,620 tied to a product or a plant) and 3,318 from 23 other countries (731 tied). Few authorities print the oval mark (Italy, Poland, Ireland, Czechia and Slovakia do) and Open Food Facts holds mostly French products, so most notices from other countries link by brand name only. Austria and Luxembourg are left out: their terms forbid re-use. Sources, terms, counts per country and how each link was measured: [docs/EUROPE.md](docs/EUROPE.md).

In the committed example, the Morbier's plant `FR-25-155-001` is also named by five notices from Switzerland, Spain, Iceland, Italy and Norway (two of them read on the pack photo), and a Slovenian notice lists the barcode of one of its products.

**Brand pages and recall record** ([an example](https://whopakit.org/#/brand/lidl), `GET /api/brand/{key}`, [brands.py](brands.py)): for each brand family or supermarket own label, the plants that make its products, the other families made there, and its French notices, by barcode or by name. The rate is notices per 1,000 of its products sold in France, compared with the 40 families closest in size: more, typical or fewer. Notices from other countries that name the family or list one of its barcodes are listed apart and never enter the rate. It is not a safety rating: notices also depend on controls, wording and product mix.

## Two backtests on official recalls

Both use the French notices (RappelConso); plant size and allergen data come from today's Open Food Facts snapshot. A lead, not a prediction.

**What happened next at the same plant** (`GET /api/recalls/cascade-backtest`, [cascade_backtest.py](cascade_backtest.py), MCP tool `recall_cascade_backtest`, [in the app](https://whopakit.org/#/allergens?casc)). After a first recall at a plant (no notice in the 180 days before, picked with only what was published by that day), **about 3 in 10 plants get another notice within 90 days** (357 of 1,222, 29.2%), **against fewer than 1 in 25 similar plants** (same country, code type and size, quiet on the same day: 3.5%). That is **about 8 times more often** (x8.3, 95% interval 7.4 to 9.2), and **still about 4 times** (x4.2, 3.8 to 4.7) against similar plants that also had recalls before, the conservative figure. In 49% of these follow-ups the later notice names another brand: other brands, same plant. RappelConso notices from 2021 to December 2026, 1,222 first recalls at 799 plants; the 30 and 180 day windows, hazards, plant sizes, years and robustness checks are in the same answer.

**Shared-plant allergens** (`GET /api/allergens/backtest`, MCP tool `allergen_backtest`). Of the 94 "undeclared allergen" recalls tied to a plant whose other products have allergen data, **80 (85.1%)** had another product of the same plant that already listed the allergen in Open Food Facts. Baselines: 74.1% for plants with about as many products with allergen data, 46.6% for a plant picked at random.

## How Relate is used, and why a single file

<picture>
  <source media="(max-width: 700px) and (prefers-color-scheme: dark)" srcset="docs/graph-schema-compact-dark.svg">
  <source media="(max-width: 700px)" srcset="docs/graph-schema-compact.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/graph-schema-dark.svg">
  <img src="docs/graph-schema.svg" alt="Whopakit's graph schema, read from the store. Plant sits at the centre. A Recall points to its Plant (AT_PLANT), to the Products it names (RECALLS), to the Country that issued it (ISSUED_IN), to the BrandFamily it names (NAMES_BRAND) and to a likely Product (LIKELY_PRODUCT); a Product points to its Plant (MADE_AT), its Brand (HAS_BRAND), which belongs to a BrandFamily (IN_FAMILY), the Countries where it is sold (SOLD_IN) and its Additives (CONTAINS), each backed by Sources (EVIDENCE). The core walk, recall to plant to the plant's other products to their own recalls, and the scan path, product to brand to brand family, are highlighted. Every label shows its node count and key properties, every arrow its relationship count, as counted in the store.">
</picture>
<p align="center"><sub>Drawn from the store itself: <code>python scripts/schema_figure.py store/sameplant.rl</code> rewrites the four SVGs in <code>docs/</code> (light, dark, and a narrow version for phones) after each build.</sub></p>

**Mode: single file.** The whole graph is one Relate store, `store/sameplant.rl` (about 117 MB, opened in-process by the `relate` Python package). It is not committed (too big for git): get it with `./scripts/fetch_store.sh` (the [release asset](https://github.com/MisterBD/whopakit/releases/tag/v1.1.0-hackathon), 53 MB gzipped, sha256 checked) or rebuild its French part from the committed extracts with `python build.py`. A 496 KB cut of it, [examples/morbier.rl](examples/morbier.rl) (the story's plant, its 142 products, 35 recalls from 7 countries), is committed and is what CI and the tests run on.

**Why a single file, and not a server.**

- **Portable.** The graph is a file you can copy, attach to an investigation, version as a release, or hand to a colleague. No database to install or keep running.
- **Inspectable.** `relate --database examples/morbier.rl --read-only "MATCH ..."` answers from the shell; the same file opens in the app, the tests and an MCP client.
- **Offline and fast.** The app opens it in-process: no network hop, queries in milliseconds, nothing to secure but a read-only file.
- **One file, every surface.** The web app (Python, embedded), the Relate CLI (the agent's `read_cypher`), Relate's MCP server (`relate serve --mcp --read-only`) and the test suite all read the same bytes. What you check is what the app serves.

**The data model** ([agent_schema.json](agent_schema.json) is the version the agent reads; counts are in [The data, in numbers](#the-data-in-numbers)):

| Node | What it is | Key properties |
|---|---|---|
| `Product` | a food product from Open Food Facts | `code` (barcode), `name`, `nutriscore`, `nova`, `greenscore`, `allergens`, `traces`, `additive_codes`, `our_score` |
| `Plant` | an EU approved plant (health mark) or a French packager code | `code` (for example `FR-25-155-001`), `country`, `kind` (approved or packager), `name`, `town`, `n_products`, `n_recalls` |
| `Brand`, `BrandFamily` | brands, with own labels grouped under their retailer | `key`, `name` |
| `Country` | where a product is sold | `code`, `name` |
| `Recall` | an official recall notice: RappelConso (France) or another European food safety authority | `id`, `date`, `title`, `title_en`, `reason`, `health_mark` (as printed), `url` (official notice), `country`, `authority`, `link` (how it reaches the graph), `hazard` |
| `Additive`, `Source` | an E-number, and the studies or rulings behind its risk level | E-number, risk level and reasons; source title, year, DOI or URL, finding |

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
| `(:AgentRun)-[:RAN]->(:AgentQuery)`, `(:AgentRun)-[:ABOUT]->(...)` | the agent's memory, written back after each run |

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

**Relate features used:** the embedded Python client (`relate-db`, one thread owns the connection), uniqueness constraints and a full-text index (`db.index.fulltext.queryNodes` for product search), `EXISTS { }` subqueries and pattern predicates, `shortestPath` over typed variable-length relationships (the "Why this product?" chain), read-only opens (`read_only=True` in scripts, `--read-only` for the CLI and MCP), the MCP server (`relate serve --mcp`, in safe mode on the public endpoint), the CLI as the agent's only tool runner, and the WebAssembly build (`relate-wasm` 1.6.0, in a Web Worker) for the in-browser playground: the whole graph as a durable OPFS store, written ahead of time by the same engine running in Node ([scripts/make_wasm_image.mjs](scripts/make_wasm_image.mjs)) and opened in the tab as is.

**Why a graph and not SQL:** the question is a path whose next hop changes with each lead (time, country, allergen, additive, brand family). Each lead is one more pattern or one more `WHERE` on the same path, not a new pipeline.

## Setup in 5 minutes

Python 3.10 or later (CI runs 3.12; also run on 3.14), `curl`, `gunzip`. No database server, no API key.

```bash
git clone https://github.com/MisterBD/whopakit.git && cd whopakit
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt            # relate-db 1.5.0, fastapi, uvicorn
./scripts/fetch_store.sh                   # store/sameplant.rl: 53 MB download, sha256 checked
python scripts/verify.py store/sameplant.rl
./run.sh                                   # http://127.0.0.1:8000 (PORT=... to change it)
```

`fetch_store.sh` ends with `OK: store/sameplant.rl (112M, sha256 e968902c...)`; `verify.py` prints three `PASS` lines and `All checks passed.` While the repository is private, the download goes through the GitHub CLI (`gh auth login` first).

**Or rebuild the store from the committed extracts** instead of downloading it (measured in a fresh copy: 2 min 14 s, 1.6 GB of memory at peak): `python build.py`. It reads `data/extract/` (Open Food Facts and RappelConso extracts) and `data/*.json` (additives, plant names), and gives the French part of the release file exactly: 229,111 nodes and 721,761 relationships, the same 8,206 French notices and their links. The notices of the other European authorities are not redistributed here: the release file adds them (3,318 notices, 1 country, 7,268 relationships), and `build.py` merges them when their files are in `data/raw/` ([docs/EUROPE.md](docs/EUROPE.md)).

**Tests** (they run on a copy of the committed example store, no download needed):

```bash
pip install -r requirements-dev.txt
python -m pytest                                   # 130 passed
python scripts/crosscheck.py examples/morbier.rl   # 29 of 29 French recalls agree with the plain-Python recount
```

**Where the persistent store lives:** `store/sameplant.rl` (git-ignored), next to `store/build-meta.json`. The app opens it read-write because the agent writes its memory there (`(:AgentRun)` nodes); the agent itself queries a read-only copy, `store/agent-ro.rl`, made on first start. `SP_STORE=/path/to/file.rl ./run.sh` runs the app on another file, for example `examples/morbier.rl` (use a copy: the app keeps it open).

**Optional:** the live agent needs the [Relate CLI](https://relatedb.ai) (`curl -sSfL https://relatedb.ai/install.sh | bash`) and an OpenRouter key (`OPENROUTER_API_KEY`), or Claude Code (`AGENT_PROVIDER=claude ./run.sh`). Without them, the agent page replays recorded runs. Settings: [docs/AGENT-API.md](docs/AGENT-API.md).

## Download the desktop app

Prefer not to set anything up? The desktop app is the same web app with the whole graph inside, in its own window, fully offline (no account, no key, no server): download, unpack, double-click. Builds for macOS (Apple Silicon and Intel), Windows and Linux are on the [desktop release](https://github.com/MisterBD/whopakit/releases/tag/desktop-v1.1.0) (about 125 MB for macOS and Windows, 305 MB for Linux).

- **macOS:** before unzipping, `xattr -d com.apple.quarantine ~/Downloads/Whopakit-macOS-arm64.zip` in Terminal, then unzip and double-click; otherwise, after the first refusal: System Settings > Privacy & Security > **Open Anyway**.
- **Windows:** zip > Properties > tick **Unblock**, then Extract All and run `Whopakit.exe`; otherwise, on "Windows protected your PC": **More info** > **Run anyway**.
- **Linux:** `tar xzf Whopakit-Linux-x64.tar.gz && ./Whopakit/Whopakit` (glibc 2.35 or newer).

The builds are unsigned, hence these one-time warnings. All brand logos and the European recall notices are inside, and the playground opens the whole graph without a network; offline, product photos, live lookups of barcodes outside the graph and the map are skipped, and the agent page plays recorded runs. Details: [desktop/FIRST-LAUNCH.md](desktop/FIRST-LAUNCH.md). Built by [.github/workflows/desktop.yml](.github/workflows/desktop.yml) with PyInstaller and pywebview; to run the launcher from a checkout: `pip install -r desktop/requirements-desktop.txt && python desktop/whopakit_desktop.py`.

## MCP: plug your own AI into the graph

Two public endpoints, read-only, no account and no key (streamable HTTP), served from a small dedicated VM:

| Endpoint | Server | Tools | For |
|---|---|---|---|
| `https://mcp.whopakit.org/tools/mcp` | Whopakit food tools ([mcp_tools.py](mcp_tools.py)) | 8 tools: `check_barcode`, `recall_sister_products`, `plant_profile`, `why_on_list`, `search`, `list_recalls`, `recall_cascade_backtest`, `allergen_backtest` | a chat assistant answering shoppers and quality teams; each answer includes the Cypher behind it, and every notice its country and how it reaches the graph |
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

Does an AI answer food questions better with this graph than with web search? Same model, same 25 questions a shopper, a quality team or a journalist would ask, two arms, graded automatically and strictly against the graph ([bench/RESULTS.md](bench/RESULTS.md), run on 9 December 2026 on store v8, before the notices of other European countries were added).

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

## The data, in numbers

Exact counts change with each rebuild. These are for store v9, built on 9 December 2026 (16:39 UTC) from the Open Food Facts export and the RappelConso notices of 8 December 2026 and the notices of 25 other European countries collected on 9 December 2026, published in the [release](https://github.com/MisterBD/whopakit/releases/tag/v1.1.0-hackathon) (sha256 `e968902c...e595`) and served by the live API (`GET /api/stats`).

| | Count |
|---|---|
| Nodes | **232,430**: 160,710 `Product`, 18,959 `Plant` (14,508 EU approved plants, 4,451 French packager codes), 20,551 `Brand`, 20,118 `BrandFamily`, 129 `Country`, 11,524 `Recall`, 407 `Additive`, 32 `Source` |
| Relationships | **729,029**: 180,826 `MADE_AT`, 179,504 `SOLD_IN`, 161,152 `HAS_BRAND`, 157,668 `CONTAINS`, 20,551 `IN_FAMILY`, 11,524 `ISSUED_IN`, 9,298 `NAMES_BRAND`, 5,426 `AT_PLANT`, 2,785 `RECALLS`, 211 `EVIDENCE`, 84 `LIKELY_PRODUCT` |
| Recall notices | 11,524 from 24 countries: 8,206 French (RappelConso) and 3,318 from 23 other national authorities (and 1 RASFF notification) |
| Recall links | 6,351 notices tied to a product or a plant: 5,254 to a plant by the health mark printed in the notice or on its pack photo, 2,285 to a product by barcode; 5,249 have at least one sister product. 5,155 notices only name a brand family, 18 only a likely product |
| Official plant names | 9,468 plants carry their official name or town from the national lists of approved establishments; 561 of them by town only, because the operator is a person |
| Product data | 49% of products have allergen data, 63% an ingredient list; 157,668 links to 407 additives (286 with no known risk, 65 limited, 43 moderate, 13 high); 99,834 products get our score |

### What was checked

Re-run on 9 December 2026, with the commands given.

- **The story, three ways.** Recall 17265 names plant `FR-25-155-001`; the plant makes 142 other products; 15 of them have a recall of their own, 7 on or before 29 January 2025 and 8 only after. `scripts/verify.py` checks it with Cypher on the committed example and on the full store; `GET /api/recall/17265` gives the same totals live; Relate's MCP server (`read_cypher`) gives the same 142.
- **An independent recount, without Relate.** `scripts/crosscheck.py` rebuilds the sister lists of every French recall from the raw files in plain Python (only the health mark parser is shared with the build) and compares them with the app's Cypher: **4,613 of 4,613 French recalls that name a plant agree**, 289,412 sister products compared. CI runs it on the example store (29 of 29). The notices of other countries are not redistributed here, so they are left out on both sides.
- **Rebuilt from scratch.** In a fresh copy, `python build.py` on the committed extracts gives the French part of the release file exactly (229,111 nodes, 721,761 relationships, the same 8,206 French notices and links), and `verify.py` and `crosscheck.py` give the same results on the rebuilt file.
- **Two backtests on years of notices.** After a first recall at a plant, about 3 in 10 plants get another notice within 90 days, against fewer than 1 in 25 similar plants (x8.3, interval 7.4 to 9.2; x4.2 against plants that also had recalls before). For 80 of 94 undeclared-allergen recalls (85.1%), another product of the same plant already listed the allergen (74.1% for plants of the same size, 46.6% at random). [Details](#two-backtests-on-official-recalls); `GET /api/recalls/cascade-backtest`, `GET /api/allergens/backtest`.
- **Links measured by hand.** Brand names read in notices: 323 of 330 right (97.9%); oval marks read on pack photos: 44 of 50, and kept only when the plant is in the graph ([docs/EUROPE.md](docs/EUROPE.md)).
- **Fresh data, every morning.** [daily-check.yml](.github/workflows/daily-check.yml) asks the RappelConso open data API for notices published since the store was built and counts those that carry the health mark of a plant in the graph or a barcode in the graph. On 9 December 2026 at 17:28 UTC: 18 new notices, 11 of them food, 5 with a health mark, and 4 the graph can already link (3 by the plant's health mark, 1 by two of its barcodes). It never fails on a source outage.
- **Read-only, really.** Relate's public MCP refuses `CREATE` ("Only MATCH queries are allowed for read-query") and, in safe mode, any unbounded read; the agent's Cypher guard refuses writes before they run.

## Data and licences

| Source | Used for | Licence |
|---|---|---|
| [Open Food Facts](https://world.openfoodfacts.org/) | products, health marks and packager codes, brands, countries, Nutri-Score, NOVA, Green-Score, allergens, ingredients, additives and their taxonomy | ODbL 1.0 (database), DbCL (contents), product images CC BY-SA |
| [RappelConso](https://rappel.conso.gouv.fr/) via [data.economie.gouv.fr](https://data.economie.gouv.fr/explore/dataset/rappelconso-v2-gtin-espaces/) | official French recall notices: barcodes, health marks, lots, sale periods | Licence Ouverte 2.0 (Etalab) |
| Food safety authorities of 23 other European countries and the EU's RASFF Window ([docs/EUROPE.md](docs/EUROPE.md)) | official recall notices: country, authority, title, brand, barcodes, health marks, lots | each authority's own terms, listed per source (CC BY 4.0, Open Government Licence, CC0, re-use with attribution, some non-commercial); Austria and Luxembourg left out |
| National lists of approved establishments ([France, DGAL](https://fichiers-publics.agriculture.gouv.fr/dgal/ListesOfficielles/)) and the EU TRACES directory, plus other national lists | official name and town of approved plants | public sector information, reused with attribution; operators who are natural persons are shown by town only |
| EFSA opinions, EU law, IARC and peer-reviewed studies | additive risk levels (32 sources, each opened and checked) | cited, linked, not copied |
| Brand logos | product cards, plant pages, graphs, Galaxy | Wikimedia Commons via Wikidata, and the brands' own websites; trademarks belong to their owners and only identify the brands ([CREDITS.md](static/assets/CREDITS.md), [logos.json](static/assets/logos/logos.json)) |

Extract dates, sizes, how health marks are read and how to rebuild every side file: [DATA.md](DATA.md). The derived database is shared under the ODbL; the notices of the other European authorities keep their own terms ([docs/EUROPE.md](docs/EUROPE.md)). Brand names appear as data only: none of these brands is involved in this project or endorses it.

## Limits

- **Same plant does not mean affected.** A sister product shares the plant, not necessarily the line, the recipe or the batch. It is a list of things to check first, not a list of things to throw away. Always read the lot numbers and dates on each official notice.
- **A plant code can be a repacking or cutting site**, not the original maker.
- **Open Food Facts is contributor data**, a snapshot of 8 December 2026, not the state on each recall date. The "as of" filter applies to recall notices, not to Open Food Facts. About half of the products have allergen data.
- **The backtests are leads, not predictions.** They use today's Open Food Facts data (plant size, allergens) and French notices only; allergens are read from the French notice text by simple patterns. Most plants with a recall get no other one.
- **Our score is ours.** It is built from public sources with a published method; it is not medical advice and not an official score. "None known" means no concern found in the sources we read.
- **Recalls outside France link thinly.** Few authorities print the oval mark, Open Food Facts holds mostly French products, and history is short where agencies rebuilt their sites: most notices of other countries only name a brand family, which says nothing about a product or a plant. Links read on pack photos and brand names read in notices are measured, not perfect (44 of 50, 97.9%). Austria and Luxembourg are left out (re-use terms); some authorities allow only non-commercial re-use ([docs/EUROPE.md](docs/EUROPE.md)).
- **The store is not updated live**: the daily check says how many new French notices a rebuild would link.

## AI usage

Whopakit was built with AI coding agents (Claude Code) under human direction: a person set the goals, made the product and data decisions, and reviewed the results; agents wrote most of the code, tests and documentation. The illustrations were generated with GPT Image 2 and Nano Banana; they show no real brand, logo or plant number (the code on the oval card is the fictional `FR 00.000.000 CE`). The in-app agent uses a model through OpenRouter (DeepSeek by default) or Claude Code, only to write read-only Cypher. Two data steps use a model through OpenRouter: English titles for the notices in other languages (shown next to the original, `title_en`), and reading oval marks and barcodes on the pack photos of notices (barcodes are also decoded without a model; a link is kept only when that plant or barcode is in the graph; marks read right on 44 of 50 photos in a hand check). Every number in the app and in this README comes from the datasets above, computed by the code in this repository. Screenshots and the walkthrough are captures of the app running on the real data (`python scripts/screenshots.py`, `python scripts/walkthrough.py`).

## History

Formerly **Same Plant**: the first version took **2nd place at the AI Tinkerers x Neo4j hackathon in Paris on 8 December 2026**. This version, renamed Whopakit (who packs it?), is the entry for the **Relate by Neo4j** hackathon. Built for it: barcode scan and product pages, official plant names, additives and our score, the assortment check, two MCP servers, the in-browser playground (now the whole graph), the graph versus web search benchmark, the daily data check, the independent recount and the tests; then, in v1.1 (store v9): recall notices from 24 European countries, brand pages and recall records, the cascade backtest, multi-hop views and the desktop app.

## License

Code: MIT ([LICENSE](LICENSE)). Derived data: ODbL, with the credits above; the recall notices of the other European authorities keep their own terms ([docs/EUROPE.md](docs/EUROPE.md)).

---

<details>
<summary><b>For the Relate by Neo4j hackathon judges</b>: where each criterion is answered, and how to rerun it</summary>

<br>

A step-by-step path with expected outputs, from the browser to a fresh clone: [docs/JUDGES.md](docs/JUDGES.md) (about 5 minutes).

| Criterion (weight) | Where to look | Rerun it |
|---|---|---|
| **Relate and connected context** (30) | [How Relate is used](#how-relate-is-used-and-why-a-single-file): one `.rl` file, 8 labels, 11 relationship types, every API answer carries its Cypher (`queries`). The core question is a path: recall `AT_PLANT` plant `<-MADE_AT-` product `<-RECALLS-` recall; multi-hop views follow brand families across plants and draw the shortest chain from a recall to a product. Relate's own MCP server, its CLI and its WebAssembly build (the whole graph in a browser tab) serve the same graph; the agent writes its memory back into it. [Benchmark](#graph-versus-web-search-benchmark): an AI with these graph tools answers 24/25 questions right, 13/25 with web search only. | `python scripts/verify.py` (3 Cypher checks on the committed example, the CLI command in [docs/JUDGES.md](docs/JUDGES.md)) |
| **Functionality and completeness** (25) | [Try it in 60 seconds](#try-it-in-60-seconds) and [What you can do with it](#what-you-can-do-with-it): scan, product page, recall check with as-of and country filters, recalls from 24 European countries, brand pages, why this product, assortment check with CSV, plant profile, cascade replay, Galaxy, agent, 8 languages, installable PWA, 2 MCP servers (8 food tools), a desktop app for macOS, Windows and Linux. 130 tests in CI on the committed example store. | `python -m pytest` ([tests/](tests)) |
| **Usefulness** (20) | The Morbier story at the top and [the backtests](#two-backtests-on-official-recalls): 8 of the Morbier's sister products were recalled within 3 weeks; after a first recall, about 3 in 10 plants get another notice within 90 days, against fewer than 1 in 25 similar plants (x8, and x4 against plants that also had recalls before); for 80 of 94 undeclared-allergen recalls (85%), another product of the plant already listed the allergen (74% for plants of the same size, 47% for a random plant); a daily job compares new official notices with the graph. Built for quality teams, inspectors, journalists and shoppers. | `curl $API/api/recalls/cascade-backtest`, `curl $API/api/allergens/backtest`, `python scripts/daily_check.py` |
| **Documentation and reproducibility** (15) | This README, [docs/JUDGES.md](docs/JUDGES.md), [DATA.md](DATA.md) (every source, licence and side file), [docs/EUROPE.md](docs/EUROPE.md) (European sources, terms, measured links), [AGENTS.md](AGENTS.md), [llms.txt](llms.txt), CI on every push, the full store as a [release asset with its sha256](https://github.com/MisterBD/whopakit/releases/tag/v1.1.0-hackathon), and its French part rebuilt exactly from the committed extracts by `python build.py`. A plain-Python recount without Relate agrees with the Cypher on every French recall that names a plant. | `./scripts/fetch_store.sh`, `python scripts/crosscheck.py store/sameplant.rl` |
| **Creativity** (10) | The join key is printed on the pack: a 2-hop question nobody answers today. Time travel ("as of" a date), recalls from 24 countries joined by the mark on the pack, shared-plant allergens, a cascade replay and its backtest, the whole graph in a browser tab, an agent that remembers in the graph, and tools that let any chat assistant answer "who packs it?" | [MCP](#mcp-plug-your-own-ai-into-the-graph) |

</details>
