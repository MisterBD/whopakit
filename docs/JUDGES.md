# Verify our numbers: a 5-minute path for judges

Every command below was run on 9 December 2026, on the store described in the README (built on 9 December 2026: recall notices from 24 European countries, plus the group and ingredient layers; 249,059 nodes, 1,011,124 relationships); the expected output is printed under it (exact counts change with each rebuild). Nothing needs an account or a key. Steps 1 to 3 need only a browser and `curl` with `python3`; step 4 needs `git` and Python 3.10 or later.

```bash
API=https://mcp.whopakit.org
```

## Minute 1: the app

| Open | You should see |
|---|---|
| [whopakit.org/#/recall/4157](https://whopakit.org/#/recall/4157) | Recall 4157 (chicken rillettes, 21 October 2021, ethylene oxide in cayenne pepper) and its rings: 1 product with the same barcode, 247 at the same plant, 3,552 that list the same pepper, 536 in other plants of the same group. Each ring has its counts, one complete path (1, 2, 2 and 6 hops), its Cypher and its measured strength (ring 1: about 4 times, x4.08 per episode; ring 3: context, not a signal). "And if this plant were recalled tomorrow?" runs the same rings on a fictitious recall inside a transaction, then rolls it back. |
| [whopakit.org/?lang=en#/product/3250392551063](https://whopakit.org/?lang=en#/product/3250392551063) | The Morbier of the story, by barcode: "Check the oval on your pack". The notices concern `FR 25.155.001 CE` only; the second plant Open Food Facts gives for this barcode is shown as not concerned. Choose "Oval unreadable": "Plant undetermined: check the oval mark", never "recalled". |
| [whopakit.org/#/product/3760074963249](https://whopakit.org/#/product/3760074963249) | A Morbier sold by Lidl. Recalled twice (notices 17473 and 17495, February 2025). Packed at plant `FR-25-155-001` (official name and town). 141 sister products from the same plant. Nutri-Score D, NOVA 4, additive E153 with its sources, our score 42 (C). |
| [whopakit.org/#/recall/17265](https://whopakit.org/#/recall/17265) | Recall of a Morbier on 29 January 2025. 142 sister products: 7 before, 8 later, 127 to check. Set "as of" to 29 January 2025: 7 before, 0 later, 135 to check. Under each view, the "Cypher sent to Relate" terminal shows the exact queries. |
| [whopakit.org/#/why/17265/3760074963249](https://whopakit.org/#/why/17265/3760074963249) | The path: notice prints `FR 25.155.001 CE`, plant `FR-25-155-001`, this product; then its own notices, 21 and 22 days later, with lot numbers. |
| [whopakit.org/#/assortment?recall=17265](https://whopakit.org/#/assortment?recall=17265) | "Load the demo", then "Check my range": 3 recalled, 1 no notice, 1 unknown (not in the graph), CSV export. |
| [whopakit.org/#/recalls?country=DE](https://whopakit.org/#/recalls?country=DE) | "Official recalls from 24 European countries", here the German ones: each notice with its authority, its original title and an English one, and how it reaches the graph (barcode, health mark, pack photo, or brand name only). |
| [whopakit.org/#/allergens?casc](https://whopakit.org/#/allergens?casc) | "What happened next at the same plant": about 3 in 10 plants get another notice within 90 days of a first recall, against fewer than 1 in 25 similar plants (x8, counting every notice). Counted once per episode, it is about 4 times: [BACKTESTS.md](BACKTESTS.md). |
| [whopakit.org/#/brand/lidl](https://whopakit.org/#/brand/lidl) | A brand page: the plants that make its products, the other brands made there, its French recall record against the 40 families closest in size, and its notices from other countries, listed apart. |
| [whopakit.org/static/play/index.html](https://whopakit.org/static/play/index.html) | Relate's WebAssembly build opens the whole graph in the tab (249,059 nodes, 1,011,124 relationships; under 15 MB on the first visit, then from the browser's private storage), with ready questions. |

On a phone, `#/scan` opens the barcode scanner.

## Minute 2: the API, with the Cypher behind every answer

```bash
curl -s $API/api/stats | python3 -c "import json,sys; d=json.load(sys.stdin)['data']; print(sum(d['counts'].values()), d['relationships'], dict(sorted(d['counts'].items())))"
```
```text
249059 1011124 {'Additive': 407, 'Alert': 8067, 'Brand': 20551, 'BrandFamily': 20118, 'Company': 7266, 'Country': 129, 'Ingredient': 1296, 'Plant': 18959, 'Product': 160710, 'Recall': 11524, 'Source': 32}
```

Recall notices by country and by how they reach the graph:

```bash
curl -s $API/api/stats | python3 -c "import json,sys; d=json.load(sys.stdin)['data']; print(d['recall_countries_n'], [(c['code'], c['notices'], c['linked']) for c in d['recall_countries'][:6]])"
curl -s "$API/api/recalls?limit=1" | python3 -c "import json,sys; d=json.load(sys.stdin)['data']; print(d['total'], {x['link']: x['n'] for x in d['by_link']})"
```
```text
24 [('FR', 8206, 5620), ('IT', 864, 287), ('DE', 415, 11), ('GB', 396, 0), ('BE', 310, 36), ('CZ', 283, 182)]
11524 {'brand_name': 5155, 'health_mark': 3885, 'barcode+health_mark': 1163, 'barcode': 1080, 'health_mark+photo': 181, 'barcode+health_mark+photo': 25, 'likely_product': 18, 'barcode+photo': 17}
```

(24 countries; per country: notices in the graph, and those tied to a product or a plant. `brand_name` notices only name a brand family: no product and no plant is said to be concerned. Sources and terms: [EUROPE.md](EUROPE.md).)

```bash
curl -s "$API/api/recall/17265?asof=2025-01-29" | python3 -c "import json,sys; print(json.load(sys.stdin)['data']['sibling_totals'])"
```
```text
{'total': 142, 'with_own': 7, 'before': 7, 'later': 0, 'to_check': 135}
```

```bash
curl -s $API/api/why/17265/3760074963249 | python3 -c "import json,sys; d=json.load(sys.stdin)['data']; print(d['path']['printed_mark'], d['path']['plant'], [(n['id'], n['days_after']) for n in d['own_notices']])"
```
```text
fr 25.155.001 ce FR-25-155-001 [('17473', 21), ('17495', 22)]
```

```bash
curl -s $API/api/allergens/backtest | python3 -c "import json,sys; d=json.load(sys.stdin)['data']; print(d['tested'], d['hits'], d['share'], d['baseline_same_size'], d['baseline'])"
```
```text
94 80 0.851 0.741 0.466
```

(94 undeclared-allergen recalls tested; in 80, another product of the same plant already listed the allergen: 85.1%, against 74.1% for plants of the same size and 46.6% for a random plant.)

```bash
curl -s $API/api/recalls/cascade-backtest | python3 -c "import json,sys; d=json.load(sys.stdin)['data']; h=d['headline']; c=[w for w in d['windows'] if w['window_days']==90][0]['size_matched_with_older_recall']; print(h['cascades'], h['events'], h['rate'], h['base'], h['lift'], h['lift_ci'], c['lift'], c['lift_ci'])"
```
```text
357 1222 0.292 0.035 8.32 [7.44, 9.22] 4.23 [3.78, 4.69]
```

(After a first recall at a plant, 357 of 1,222 plants got another notice within 90 days, 29.2%; similar plants quiet on the same day: 3.5%. That is x8.32 counting every notice. In half of these cases every later notice belonged to the same episode (same hazard within 7 days, same lot or same product); counted once per episode, it is x4.08 (3.47 to 4.72), the README's headline: `python scripts/rings_backtest.py store/sameplant.rl -o rings.json`, recounted by `python scripts/verify_rings.py store/sameplant.rl rings.json`, details in [BACKTESTS.md](BACKTESTS.md#rerun). A retrospective reconstruction, not a prediction.)

The rings of recall 4157, each product counted once, in its closest ring (ring, products, hops of the example path):

```bash
curl -s $API/api/recall/4157/rings | python3 -c "import json,sys; d=json.load(sys.stdin)['data']; print([(r['ring'], r['counts']['products'], r['example_path']['hops']) for r in d['rings']])"
```
```text
[(0, 1, 1), (1, 247, 2), (2, 3552, 2), (3, 536, 6)]
```

"What if this plant were recalled tomorrow?": a fictitious recall is written at the plant inside a Relate transaction, its rings are read, then the transaction is rolled back. The answer carries the proof:

```bash
curl -s $API/api/whatif/plant/FR-72-331-001 | python3 -c "import json,sys; p=json.load(sys.stdin)['data']['proof']; print([(k, p[k]['nodes'], p[k]['relationships']) for k in ('before', 'inside_transaction', 'after_rollback')], p['fictitious_recall_left'])"
```
```text
[('before', 249059, 1011124), ('inside_transaction', 249060, 1011125), ('after_rollback', 249059, 1011124)] 0
```

Every answer has a `queries` array: the Cypher, its parameters, the row count and the milliseconds. Add `| python3 -m json.tool | less` to read it.

## Minute 3: MCP, the way an AI client sees it

The food tools (our server, `/tools/mcp`):

```bash
curl -s $API/tools/mcp -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | python3 -c "import json,sys; print([t['name'] for t in json.load(sys.stdin)['result']['tools']])"
```
```text
['check_barcode', 'recall_sister_products', 'plant_profile', 'why_on_list', 'search', 'list_recalls', 'recall_cascade_backtest', 'allergen_backtest', 'recall_rings', 'ingredient_exposure']
```

```bash
curl -s $API/tools/mcp -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"check_barcode","arguments":{"barcode":"3760074963249"}}}' | python3 -c "import json,sys; d=json.load(sys.stdin)['result']['structuredContent']; print(d['recalled'], [r['id'] for r in d['own_recalls']], d['plants'][0]['code'], d['sister_products_total'])"
```
```text
True ['17495', '17473'] FR-25-155-001 141
```

Relate's own MCP server (`get_schema`, `read_cypher`) is not on that host, by choice: free Cypher on a shared server lets one query take all its memory. It runs on your machine instead, over stdio, on the 0.5 MB Morbier cut loaded from its URL (no clone; [Relate CLI](https://relatedb.ai) needed). One read, then a write that is refused:

```bash
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"judge","version":"0"}}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"read_cypher","arguments":{"statement":"MATCH (r:Recall {id: \"17265\"})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(p:Product) WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(p) } RETURN pl.code AS plant, count(DISTINCT p) AS sisters LIMIT 5"}}}' \
  '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"read_cypher","arguments":{"statement":"CREATE (n:Test) RETURN n"}}}' \
| relate serve --database :memory: --load https://whopakit.org/static/data/morbier.rl --read-only --mcp stdio 2>/dev/null \
| python3 -c "import json,sys; [print(r['id'], r['result']['content'][0]['text'][:80] if r['id'] == 3 else json.loads(r['result']['content'][0]['text'])['rows']) for r in map(json.loads, sys.stdin) if r.get('id') in (2, 3)]"
```
```text
2 [{'plant': 'FR-25-155-001', 'sisters': 142}]
3 Only MATCH queries are allowed for read-query
```

To use them from Claude Code: `claude mcp add --transport http whopakit $API/tools/mcp`, and `claude mcp add whopakit-graph -- relate serve --database :memory: --load https://whopakit.org/static/data/morbier.rl --read-only --mcp stdio` (the whole graph: `--load https://whopakit.org/static/data/whopakit.rl`, 128 MB). In the Claude app: Settings, Connectors, Add custom connector, paste the `/tools/mcp` URL.

## Minute 4: one Cypher query, without cloning

With the [Relate CLI](https://relatedb.ai) (`curl -sSfL https://relatedb.ai/install.sh | bash`; Windows: `irm https://relatedb.ai/install.ps1 | iex`), `--load` reads a 0.5 MB cut of the graph from its URL into memory (the same file as `examples/morbier.rl`, sha256 `ca010be9...7249a0c1f`):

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

With `uv` instead, in PowerShell, and three more queries: [TRY-WITHOUT-CLONE.md](TRY-WITHOUT-CLONE.md).

## Minute 5 and after: reproduce it on your machine

The repository ships a 496 KB cut of the graph (`examples/morbier.rl`: one plant, its 142 products, 35 recalls from 7 countries). No download, no build:

```bash
git clone https://github.com/MisterBD/whopakit.git && cd whopakit
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
python scripts/verify.py
```
```text
PASS Recall 17265 (Morbier, 29 Jan 2025) names plant FR-25-155-001 by its health mark
PASS The same plant makes 142 other products in Open Food Facts (its sister products)
PASS 15 sister products have a recall of their own: 7 on or before 29 Jan 2025, 8 only after it
All checks passed.
```
(Each check also prints its Cypher, the expected values and the values found.)

```bash
python -m pytest
python scripts/crosscheck.py
```
```text
136 passed
examples/morbier.rl: 29 of 29 French recalls that name a plant agree with the plain-Python recount (4,093 sister products compared)
```

`crosscheck.py` recomputes the sister products of every French recall from the raw extracts in plain Python, without Relate, and compares them with the app's Cypher (the notices of the other countries are not redistributed here, so they are left out on both sides).

The full graph (about 128 MB, from the release, sha256 checked), then the same checks on it:

```bash
./scripts/fetch_store.sh
python scripts/verify.py store/sameplant.rl
python scripts/crosscheck.py store/sameplant.rl
```
```text
OK: store/sameplant.rl (122M, sha256 14b23fed2d2c081be6ce3483836b52eff2d6a0be5938fa52993ca7de531bd009)
...
All checks passed.
store/sameplant.rl: 4613 of 4613 French recalls that name a plant agree with the plain-Python recount (289,412 sister products compared)
```

To rebuild it from the committed extracts instead: `python build.py` (about 2 minutes 15 seconds, 1.6 GB of memory) gives its French part exactly (229,111 nodes, 721,761 relationships; the release adds the 3,318 notices of other countries and the group and ingredient layers), and `verify.py` and `crosscheck.py` give the same results on it.

Then `./run.sh` and open http://127.0.0.1:8000: the same app as the live one, on your copy of the file.

With the [Relate CLI](https://relatedb.ai) (`curl -sSfL https://relatedb.ai/install.sh | bash`), the file answers from the shell:

```bash
relate --database examples/morbier.rl --read-only --mode table "MATCH (r:Recall {id: '17265'})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(p:Product) WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(p) } RETURN pl.code AS plant, pl.town AS town, count(DISTINCT p) AS sister_products"
```
```text
+-----------------+----------+-----------------+
| plant           | town     | sister_products |
+-----------------+----------+-----------------+
| "FR-25-155-001" | "Cleron" | 142             |
+-----------------+----------+-----------------+
```

The same plant in notices from other countries (`ISSUED_IN`):

```bash
relate --database examples/morbier.rl --read-only --mode table "MATCH (r:Recall)-[:AT_PLANT]->(:Plant {code: 'FR-25-155-001'}) MATCH (r)-[:ISSUED_IN]->(c:Country) RETURN c.code AS country, count(r) AS notices ORDER BY notices DESC, country"
```
```text
+---------+---------+
| country | notices |
+---------+---------+
| "FR"    | 29      |
| "CH"    | 1       |
| "ES"    | 1       |
| "IS"    | 1       |
| "IT"    | 1       |
| "NO"    | 1       |
+---------+---------+
```

## Where to read the code

| File | What it holds |
|---|---|
| [app.py](../app.py) | the API: every route is one or a few Cypher queries, returned with the answer |
| [build.py](../build.py) | raw extracts to one Relate file: health mark parser (every European country), brand families, recall links (barcode, health mark, pack photo, brand name), additives, plant names |
| [brands.py](../brands.py), [cascade_backtest.py](../cascade_backtest.py) | brand pages and recall record; the cascade backtest and the multi-hop queries (plants of the same brand families, shortest chain from a recall to a product) |
| [mcp_tools.py](../mcp_tools.py) | the food tools MCP server (10 tools, `recall_rings` among them, JSON-RPC by hand, no extra dependency) |
| `layer_groups.py`, `layer_ingredients.py` | the group and ingredient layers, added by `build.py` with `SP_LAYERS=groups,ingredients` |
| [scripts/rings_backtest.py](../scripts/rings_backtest.py), [scripts/verify_rings.py](../scripts/verify_rings.py) | the backtests of the three rings (every notice, one per episode, conservative; ring 2 with the 2021 wave set aside for both groups) and their separate recount; outputs with the store's sha256 in [rings/](rings/) |
| [additives.py](../additives.py) | our score and the additive helpers (`CONTAINS`, `EVIDENCE`) |
| [agent_core.py](../agent_core.py), [agent_api.py](../agent_api.py) | the agent: read-only Cypher guard, Relate CLI, memory written back as `(:AgentRun)` |
| [scripts/verify.py](../scripts/verify.py), [scripts/crosscheck.py](../scripts/crosscheck.py), [tests/](../tests) | the checks above |
| [scripts/daily_check.py](../scripts/daily_check.py) | the daily comparison with the live RappelConso feed ([workflow](../.github/workflows/daily-check.yml)) |
| [DATA.md](../DATA.md), [EUROPE.md](EUROPE.md) | every source, licence, extract date and rebuild command; the European recall sources, their terms and how each link was measured |
