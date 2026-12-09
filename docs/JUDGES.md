# Whopakit in 5 minutes: a path for judges

Every command below was run on 9 December 2026, on the store built on 8 December 2026; the expected output is printed under it (exact counts change with each rebuild). Nothing needs an account or a key. Steps 1 to 3 need only a browser and `curl` with `python3`; step 4 needs `git` and Python 3.10 or later.

```bash
API=https://mcp.whopakit.org
```

## Minute 1: the app

| Open | You should see |
|---|---|
| [whopakit.org/#/product/3760074963249](https://whopakit.org/#/product/3760074963249) | A Morbier sold by Lidl. Recalled twice (notices 17473 and 17495, February 2025). Packed at plant `FR-25-155-001` (official name and town). 141 sister products from the same plant. Nutri-Score D, NOVA 4, additive E153 with its sources, our score 42 (C). |
| [whopakit.org/#/recall/17265](https://whopakit.org/#/recall/17265) | Recall of a Morbier on 29 January 2025. 142 sister products: 7 before, 8 later, 127 to check. Set "as of" to 29 January 2025: 7 before, 0 later, 135 to check. Under each view, the "Cypher sent to Relate" terminal shows the exact queries. |
| [whopakit.org/#/why/17265/3760074963249](https://whopakit.org/#/why/17265/3760074963249) | The path: notice prints `FR 25.155.001 CE`, plant `FR-25-155-001`, this product; then its own notices, 21 and 22 days later, with lot numbers. |
| [whopakit.org/#/assortment?recall=17265](https://whopakit.org/#/assortment?recall=17265) | "Load the demo", then "Check my range": 3 recalled, 1 no notice, 1 unknown (not in the graph), CSV export. |

If `whopakit.org` does not resolve yet, use `same-plant.vercel.app` with the same paths. On a phone, `#/scan` opens the barcode scanner.

## Minute 2: the API, with the Cypher behind every answer

```bash
curl -s $API/api/stats | python3 -c "import json,sys; d=json.load(sys.stdin)['data']; print(sum(d['counts'].values()), d['relationships'], d['counts'])"
```
```text
226478 707065 {'Product': 160710, 'Plant': 18959, 'Brand': 20551, 'BrandFamily': 20118, 'Country': 128, 'Recall': 5573, 'Additive': 407, 'Source': 32}
```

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
92 78 0.848 0.742 0.467
```

(92 undeclared-allergen recalls tested; in 78, another product of the same plant already listed the allergen: 84.8%, against 74.2% for plants of the same size and 46.7% for a random plant.)

Every answer has a `queries` array: the Cypher, its parameters, the row count and the milliseconds. Add `| python3 -m json.tool | less` to read it.

## Minute 3: MCP, the way an AI client sees it

The food tools (our server, `/tools/mcp`):

```bash
curl -s $API/tools/mcp -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | python3 -c "import json,sys; print([t['name'] for t in json.load(sys.stdin)['result']['tools']])"
```
```text
['check_barcode', 'recall_sister_products', 'plant_profile', 'why_on_list', 'search', 'allergen_backtest']
```

```bash
curl -s $API/tools/mcp -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"check_barcode","arguments":{"barcode":"3760074963249"}}}' | python3 -c "import json,sys; d=json.load(sys.stdin)['result']['structuredContent']; print(d['recalled'], [r['id'] for r in d['own_recalls']], d['plants'][0]['code'], d['sister_products_total'])"
```
```text
True ['17495', '17473'] FR-25-155-001 141
```

Relate's own MCP server on the full graph (`/mcp`, read-only, safe mode: add a `LIMIT`):

```bash
curl -s $API/mcp -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"read_cypher","arguments":{"statement":"MATCH (r:Recall {id: \"17265\"})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(p:Product) WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(p) } RETURN pl.code AS plant, count(DISTINCT p) AS sisters LIMIT 5"}}}' | python3 -c "import json,sys; print(json.loads(json.load(sys.stdin)['result']['content'][0]['text'])['rows'])"
```
```text
[{'plant': 'FR-25-155-001', 'sisters': 142}]
```

A write is refused:

```bash
curl -s $API/mcp -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' -d '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"read_cypher","arguments":{"statement":"CREATE (n:Test) RETURN n"}}}' | python3 -c "import json,sys; print(json.load(sys.stdin)['result']['content'][0]['text'])"
```
```text
Only MATCH queries are allowed for read-query
```

To use it from Claude Code: `claude mcp add --transport http whopakit $API/tools/mcp`. In the Claude app: Settings, Connectors, Add custom connector, paste the `/tools/mcp` URL.

## Minutes 4 and 5: reproduce it on your machine

The repository ships a 446 KB cut of the graph (`examples/morbier.rl`: one plant, its 142 products, 29 recalls). No download, no build:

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
34 passed
examples/morbier.rl: 29 of 29 recalls that name a plant agree with the plain-Python recount (4,093 sister products compared)
```

`crosscheck.py` recomputes the sister products of every recall from the raw extracts in plain Python, without Relate, and compares them with the app's Cypher.

The full graph (115 MB, from the release, sha256 checked), then the same checks on it:

```bash
./scripts/fetch_store.sh
python scripts/verify.py store/sameplant.rl
python scripts/crosscheck.py store/sameplant.rl
```
```text
OK: store/sameplant.rl (103M, sha256 549dfbd9fe7dc432edd2a17dc704094c261842f89667815ec0293bd85d8004f1)
...
All checks passed.
store/sameplant.rl: 4555 of 4555 recalls that name a plant agree with the plain-Python recount (287,830 sister products compared)
```

While the repository is private, `fetch_store.sh` downloads through the GitHub CLI (`gh auth login` first). To rebuild the same file from the committed extracts instead: `python build.py` (about 2.5 minutes, 1.6 GB of memory).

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

## Where to read the code

| File | What it holds |
|---|---|
| [app.py](../app.py) | the API: every route is one or a few Cypher queries, returned with the answer |
| [build.py](../build.py) | raw extracts to one Relate file: health mark parser, brand families, recall links, additives, plant names |
| [mcp_tools.py](../mcp_tools.py) | the food tools MCP server (JSON-RPC by hand, no extra dependency) |
| [additives.py](../additives.py) | our score and the additive helpers (`CONTAINS`, `EVIDENCE`) |
| [agent_core.py](../agent_core.py), [agent_api.py](../agent_api.py) | the agent: read-only Cypher guard, Relate CLI, memory written back as `(:AgentRun)` |
| [scripts/verify.py](../scripts/verify.py), [scripts/crosscheck.py](../scripts/crosscheck.py), [tests/](../tests) | the checks above |
| [scripts/daily_check.py](../scripts/daily_check.py) | the daily comparison with the live RappelConso feed ([workflow](../.github/workflows/daily-check.yml)) |
| [DATA.md](../DATA.md) | every source, licence, extract date and rebuild command |
