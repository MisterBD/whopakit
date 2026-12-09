# Query Whopakit without cloning

`morbier.rl` is a 0.5 MB cut of the Whopakit graph around the story of the [README](../README.md): plant `FR-25-155-001`, the 142 products made there, their 29 brands and 24 brand families, the 11 countries they are sold in or recalled from, the 35 recalls that name the plant or one of its products, 2 additives and their 3 sources. That is 247 nodes and 572 relationships. It is the same file as [examples/morbier.rl](../examples/morbier.rl) in this repository, cut from the full store by [scripts/make_example.py](../scripts/make_example.py) before the group and ingredient layers were added (so it has no ring 2 or 3).

| | |
|---|---|
| URL | `https://whopakit.org/static/data/morbier.rl` |
| Size | 507,904 bytes |
| sha256 | `ca010be94e68ca1642635f018ee4fdbbc3c54aa917be2aab46518457249a0c1f` |

Tested on 9 December 2026 with the Relate CLI 1.5.0 and 1.6.0 (Linux), PowerShell 7.7, and `uv` 0.10 and 0.13 (a fresh install with an empty cache) with `relate-db` 1.6.0.

## With the Relate CLI (Linux, macOS, Windows)

Install it once:

```bash
curl -sSfL https://relatedb.ai/install.sh | bash          # Linux and macOS, into ~/.local/bin
```
```powershell
irm https://relatedb.ai/install.ps1 | iex                  # Windows PowerShell
```

Then one command. `--load` fetches the file from its URL into an in-memory store, read-only, and keeps nothing on disk:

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

Relate first prints one line on standard error (`--load https://...: downloaded to a private temp copy, turning into the in-memory store`). The same 2-hop question, recall 17265 on 29 January 2025: its plant, the other products of that plant, and those with a notice of their own before or after that day.

In PowerShell, the same query on one line:

```powershell
relate --load https://whopakit.org/static/data/morbier.rl --mode table "MATCH (r:Recall {id: '17265'})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(p:Product) WHERE NOT (r)-[:RECALLS]->(p) OPTIONAL MATCH (p)<-[:RECALLS]-(r2:Recall) WITH r, pl, p, min(r2.date) AS first RETURN pl.code AS plant, count(p) AS sister_products, count(CASE WHEN first <= r.date THEN 1 END) AS recalled_before, count(CASE WHEN first > r.date THEN 1 END) AS recalled_later"
```

## With `uv` and the Python package (no Relate CLI)

```bash
curl -sLO https://whopakit.org/static/data/morbier.rl
uv run --no-project --with relate-db python -c "import relate; print(relate.connect('morbier.rl', read_only=True).execute(\"MATCH (r:Recall {id: '17265'})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(p:Product) WHERE NOT (r)-[:RECALLS]->(p) OPTIONAL MATCH (p)<-[:RECALLS]-(r2:Recall) WITH r, pl, p, min(r2.date) AS first RETURN pl.code AS plant, count(p) AS sister_products, count(CASE WHEN first <= r.date THEN 1 END) AS recalled_before, count(CASE WHEN first > r.date THEN 1 END) AS recalled_later\").fetchall())"
```
```text
[{'plant': 'FR-25-155-001', 'sister_products': 142, 'recalled_before': 7, 'recalled_later': 8}]
```

Check the file you downloaded: `sha256sum morbier.rl` (macOS: `shasum -a 256 morbier.rl`) prints `ca010be94e68ca16...57249a0c1f`.

## Three more questions for the same file

Each one runs the same way: `relate --load https://whopakit.org/static/data/morbier.rl --mode table "<query>"`.

**The 8 sister products recalled only after 29 January 2025**, with the date of their first notice (8 rows, from 31 January to 19 February 2025):

```cypher
MATCH (r:Recall {id: '17265'})-[:AT_PLANT]->(:Plant)<-[:MADE_AT]-(p:Product)<-[:RECALLS]-(r2:Recall)
WITH r, p, min(r2.date) AS first WHERE first > r.date
RETURN p.code AS barcode, p.name AS product, first AS first_recall ORDER BY first_recall, barcode
```

**Why is this Morbier on the list?** The path from the recall to one product, then that product's own notices:

```cypher
MATCH (r:Recall {id: '17265'})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(p:Product {code: '3760074963249'})<-[:RECALLS]-(r2:Recall)
RETURN r.health_mark AS printed_mark, pl.code AS plant, p.name AS product, r2.id AS its_recall, r2.date AS recalled_on
ORDER BY recalled_on
```
```text
+--------------------+-----------------+-----------+------------+--------------+
| printed_mark       | plant           | product   | its_recall | recalled_on  |
+--------------------+-----------------+-----------+------------+--------------+
| "fr 25.155.001 ce" | "FR-25-155-001" | "Morbier" | "17473"    | "2025-02-19" |
| "fr 25.155.001 ce" | "FR-25-155-001" | "Morbier" | "17495"    | "2025-02-20" |
+--------------------+-----------------+-----------+------------+--------------+
```

The recall printed the mark; Open Food Facts lists the same plant code on this Morbier; the product got two notices of its own, 21 and 22 days later.

**The same plant in notices from other countries** (`ISSUED_IN`):

```cypher
MATCH (r:Recall)-[:AT_PLANT]->(:Plant {code: 'FR-25-155-001'})
MATCH (r)-[:ISSUED_IN]->(c:Country)
RETURN c.code AS country, count(r) AS notices ORDER BY notices DESC, country
```
Six rows: `FR` 29, then `CH`, `ES`, `IS`, `IT` and `NO` with 1 each.

## The full graph

The cut holds one plant. The full store (about 128 MB, every plant, recall, product, company and ingredient) is a [release asset](https://github.com/MisterBD/whopakit/releases) with its sha256: see [SETUP.md](SETUP.md). The public MCP server answers Cypher on the full graph without any download: [MCP.md](MCP.md).
