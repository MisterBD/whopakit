# Whopakit, feature by feature

Everything the app does, with a link to try each feature on the live app and a screenshot. Figures are for the store built on 9 December 2026, with the group and ingredient layers. Back to the [README](../README.md).

## The story in full

On 29 January 2025, a Morbier cheese was recalled in France: suspected E. coli. The official notice named one product and one brand. Almost as a footnote, it also printed the small oval mark from the pack: `FR 25.155.001 CE`.

You will find that oval on most packs of cheese, ham, yogurt or fish sold in the EU. It is the approval number of the plant that made or packed the food. So we followed it.

Behind that number is one plant, and it fills packs for **142 other products**: 24 brand families, from national brands to supermarket own labels, sold in 5 countries. 7 of them had already been recalled. **8 more were recalled within three weeks**, under other brands; one of them is a Morbier sold by Lidl. The other 127 were never named in any notice.

Whopakit does that walk for you. Scan a barcode or open a recall, and it shows the plant behind the pack and its **sister products** (same plant, other brands), with their own recalls, before or after, their scores, additives and allergens. **Same plant does not mean affected**: it means "look here next".

## Try it in 60 seconds

Each step is one link (on a phone, the app installs as a PWA, with a Scan shortcut).

1. **Scan, or open a product page.** [Lidl Morbier, barcode 3760074963249](https://whopakit.org/#/product/3760074963249): recalled twice in February 2025, packed at plant `FR-25-155-001` (official name and town), **141 sister products** under other brands, Nutri-Score, NOVA, additives with their sources, our own score. On a phone: [open the scanner](https://whopakit.org/#/scan).
2. **Open a recall.** [Recall 17265, the Morbier of 29 January 2025](https://whopakit.org/#/recall/17265): **142 sister products**, 7 recalled before, 8 later, 127 to check. Set "as of" to 29 January 2025 to see the list as it stood that day: 7 before, 135 to check.
3. **See the rings.** [Recall 4157](https://whopakit.org/#/recall/4157) (chicken rillettes, 21 October 2021, ethylene oxide in cayenne pepper): 1 product with the same barcode, 247 at the same plant, 3,552 that list the same pepper, 536 in other plants of the same group, each ring with one complete path, its Cypher and its measured strength. "And if this plant were recalled tomorrow?" runs the same rings on a fictitious recall inside a transaction, then rolls it back.
4. **Check the oval.** [The Morbier of the story, by barcode](https://whopakit.org/?lang=en#/product/3250392551063): the notices concern `FR 25.155.001 CE` only, and the second plant Open Food Facts gives for this barcode is shown as not concerned. If the oval cannot be read: "Plant undetermined: check the oval mark", never "recalled".
5. **Ask why.** [Why is this Morbier on the list?](https://whopakit.org/#/why/17265/3760074963249): the path recall, health mark, plant, product, then its own two notices, 21 and 22 days later, with their lot numbers.
6. **Check a whole range (quality teams).** [Assortment check](https://whopakit.org/#/assortment?recall=17265), "Load the demo", "Check my range": recalled, no notice, not in the graph, with a CSV export. Plain Cypher, no AI.
7. **Look across Europe.** [Recalls from 24 countries](https://whopakit.org/#/recalls?country=DE) (here Germany), each with its authority, its original title and an English one, and how it reaches the graph; a [brand page](https://whopakit.org/#/brand/lidl) with its plants and its recall record; [what happened next at the same plant](https://whopakit.org/#/allergens?casc), backtested.
8. **Run Relate in your browser.** [The playground](https://whopakit.org/static/play/index.html) loads Relate's WebAssembly build and opens the **whole graph** in the tab (249,059 nodes, 1,011,124 relationships): a download of under 15 MB on the first visit, kept in the browser's private file system (OPFS) and reopened from there (on a phone, a 45-plant slice first). Ready Cypher questions, results as a table or a graph, no server.
9. **Ask with your own AI.** In Claude Code: `claude mcp add --transport http whopakit https://mcp.whopakit.org/tools/mcp`, then ask "Is barcode 3760074963249 recalled, and what else comes out of its plant?". [MCP.md](MCP.md).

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
- **The rings**: on every recall, the products to check first, ring by ring: same barcode, same plant (2 hops), same ingredient (up to 4 hops down the ingredient taxonomy, 6 in all), same group (6 hops on recall 4157). Each ring has its counts (products, plants, brands), the products already recalled before and after, one complete path with its hop count, its Cypher, and its measured strength ([BACKTESTS.md](BACKTESTS.md)). A product counts once, in the closest ring; a notice limited to one plant starts the rings from that plant only.
- **What if**: the same rings for a recall that does not exist yet, at any plant: a fictitious recall is written inside a Relate transaction, its rings are read, then the transaction is rolled back, with the node counts before, inside and after as proof.
- **The oval decides**: for a recall limited to one plant (76 French notices say so themselves), the app asks which oval is on your pack, shows the other plants of the same barcode as not concerned, and answers "Plant undetermined: check the oval mark" when it cannot be read.
- **Recall check**: every sister product of a recall, sorted into before, later and check, with an **as of** date (only the notices published by then count) and a **sold in** country filter, both plain Cypher parameters.
- **Why this product?**: the graph path from a recall to one product, link by link, then the product's own notices with lots, sale period and days before or after.
- **Assortment check** for quality teams: paste up to 500 barcodes, optionally against one recall: recalled, same plant as this recall, plant with other notices, no notice, unknown. CSV export.
- **Recalls from 24 European countries**: 11,524 official notices, French and from 23 other national authorities, filtered by country and by how they reach the graph: barcode, health mark, read on the pack photo, or brand name only (then no product and no plant is said to be concerned). [Below](#recalls-from-24-european-countries).
- **Brand pages and recall record**: one page per brand family or supermarket own label: the plants that make its products, the other brands made there, its products' scores, and its French recall record (notices per 1,000 products sold in France, against the 40 families closest in size; not a safety rating). Notices from other countries are listed apart.
- **Multi-hop views**: on a plant page, the other plants that make products for the same independent brand families, with their recent notices (two `MATCH` clauses over `IN_FAMILY`, a few milliseconds on the full graph); "Why this product?" draws the shortest chain from a recall to any product over `AT_PLANT`, `RECALLS`, `MADE_AT`, `HAS_BRAND` and `IN_FAMILY` (`shortestPath`, up to 8 hops).
- **Shared-plant allergens**: allergens handled elsewhere in the plant that the pack mentions neither as an ingredient nor as a trace, with a backtest on official recalls (80 of 94).
- **What happened next**: on every recall, the plant's later notices, next to the cascade backtest ([BACKTESTS.md](BACKTESTS.md)).
- **Food scores and additives**: Nutri-Score, NOVA, Green-Score; each additive with its risk level and the sources behind it; our own transparent score (nutrition 50%, additives 30%, processing 20%, method shown with every score); a plant profile over everything made there.
- **Cascade replay** (a plant's recalls, day by day), **Who really makes it?** (plants ranked by brand families and countries) and the **Galaxy** (a WebGL map of the most connected plants, brand families and countries, with brand logos).
- **Ask the agent**: a question in plain language becomes read-only Cypher you watch go by; answers cite recall ids, plant codes and barcodes; each run is written back into the graph as memory. Local mode: Claude Code on Relate's MCP server; public mode: a small model through OpenRouter calling the Relate CLI, behind hard limits ([AGENT-API.md](AGENT-API.md)).
- **The whole graph in your browser**: Relate's WebAssembly build opens all 249,059 nodes and 1,011,124 relationships in a tab, with no server ([static/play/](../static/play/)); the store image is built ahead of time by the same engine in Node (`scripts/make_wasm_graph.py`, then `scripts/make_wasm_image.mjs`).
- **A desktop app** for macOS, Windows and Linux: the same app and the graph without the group and ingredient layers (no rings yet), offline ([SETUP.md](SETUP.md#download-the-desktop-app)).
- **8 languages** (English, French, German, Spanish, Italian, Polish, Dutch, Portuguese), an installable **PWA**, and a pitch deck at `/static/deck/index.html`.

<table>
  <tr>
    <td width="33%"><a href="screenshots/recall-17265.png"><img src="screenshots/recall-17265.png" alt="Recall check for a Morbier recalled on 29 January 2025: 7 sister products already recalled by their own notice, 8 recalled later, 127 to check, with the as-of date and country filters."></a></td>
    <td width="33%"><a href="screenshots/why-17265-3760074963249.png"><img src="screenshots/why-17265-3760074963249.png" alt="Why this product? The recall prints health mark FR 25.155.001 CE, Open Food Facts lists the same plant code on a Morbier sold by Lidl, which got its own recall 21 days later."></a></td>
    <td width="33%"><a href="screenshots/recall-23907-allergens.png"><img src="screenshots/recall-23907-allergens.png" alt="Undeclared allergens card for a recall over eggs and mustard: in the same plant, 8 of 16 sister products with allergen data contain or may contain at least one of them."></a></td>
  </tr>
  <tr>
    <td align="center"><sub>Recall check: before, later, check</sub></td>
    <td align="center"><sub>Why this product?</sub></td>
    <td align="center"><sub>Shared-plant allergens</sub></td>
  </tr>
  <tr>
    <td><a href="screenshots/product-3760074963249.png"><img src="screenshots/product-3760074963249.png" alt="Product page after a scan: the Lidl Morbier was recalled on 20 February 2025, lots and sale dates, then the plant SA PERRIN VERMOT in Cleron and its sister products."></a></td>
    <td><a href="screenshots/assortment-17265.png"><img src="screenshots/assortment-17265.png" alt="Assortment check for a quality team: five barcodes checked against recall 17265, each with an action: recalled, same plant as this recall, no notice found, unknown."></a></td>
    <td><a href="screenshots/agent.png"><img src="screenshots/agent.png" alt="Ask the agent: a recorded run on recall 17265, with each Cypher query the agent wrote, its row count and run time, the answer citing recall ids, plant codes and barcodes, and the agent memory read back from the graph."></a></td>
  </tr>
  <tr>
    <td align="center"><sub>Product page after a scan</sub></td>
    <td align="center"><sub>Assortment check for quality teams</sub></td>
    <td align="center"><sub>Ask the agent (replay of a real run)</sub></td>
  </tr>
  <tr>
    <td><a href="screenshots/recall-17265-graph.png"><img src="screenshots/recall-17265-graph.png" alt="Graph from the recall to its sister products: the plant FR-25-155-001 in the middle, brand families around it, recalled brands in terracotta, countries on the rim."></a></td>
    <td><a href="screenshots/plant-FR-25-155-001-scores.png"><img src="screenshots/plant-FR-25-155-001-scores.png" alt="Score profile of plant FR-25-155-001: most graded products are Nutri-Score D and NOVA 3; milk is the allergen handled there."></a></td>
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

8,206 French notices are in the graph (5,620 tied to a product or a plant) and 3,318 from 23 other countries (731 tied). Few authorities print the oval mark (Italy, Poland, Ireland, Czechia and Slovakia do) and Open Food Facts holds mostly French products, so most notices from other countries link by brand name only. Austria and Luxembourg are left out: their terms forbid re-use. Sources, terms, counts per country and how each link was measured: [EUROPE.md](EUROPE.md).

In the committed example, the Morbier's plant `FR-25-155-001` is also named by five notices from Switzerland, Spain, Iceland, Italy and Norway (two of them read on the pack photo), and a Slovenian notice lists the barcode of one of its products.

**Brand pages and recall record** ([an example](https://whopakit.org/#/brand/lidl), `GET /api/brand/{key}`, [brands.py](../brands.py)): for each brand family or supermarket own label, the plants that make its products, the other families made there, and its French notices, by barcode or by name. The rate is notices per 1,000 of its products sold in France, compared with the 40 families closest in size: more, typical or fewer. Notices from other countries that name the family or list one of its barcodes are listed apart and never enter the rate. It is not a safety rating: notices also depend on controls, wording and product mix.
