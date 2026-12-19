# Numbers and checks

Exact counts, the checks behind every number of the README, the benchmark and the limits. Back to the [README](../README.md).

## The data, in numbers

Exact counts change with each rebuild. These are for the store built on 18 December 2026 (rebuilt four times on 19 December from the same files, with corrected notice titles, then corrected hazard classes, then natural toxins and conservation faults classed again, then lifted and closed notices set apart and allergen lists completed) from the Open Food Facts export of 8 December 2026, the RappelConso notices published up to 18 December 2026 (food notices up to 14 December), the notices of other European authorities collected on 18 December 2026, and the group and ingredient layers (sha256 `3042b523...d4e2`, 129.6 MB), as served by the live API (`GET /api/stats`). The store of 9 December 2026 (notices up to 8 December) stays in [release v1.2.0](https://github.com/MisterBD/whopakit/releases/tag/v1.2.0) (sha256 `14b23fed...d009`).

| | Count |
|---|---|
| Nodes | **249,045**: 160,710 `Product`, 18,959 `Plant` (14,508 EU approved plants, 4,451 French packager codes), 20,551 `Brand`, 20,118 `BrandFamily`, 129 `Country`, 11,490 `Recall`, 407 `Additive`, 32 `Source`, 7,266 `Company`, 1,296 `Ingredient`, 8,087 `Alert` |
| Relationships | **1,012,335**: 244,303 `HAS_INGREDIENT`, 180,826 `MADE_AT`, 179,504 `SOLD_IN`, 161,152 `HAS_BRAND`, 157,668 `CONTAINS`, 20,551 `IN_FAMILY`, 19,577 `ISSUED_IN` (11,490 recalls, 8,087 alerts), 17,204 `CONCERNS_INGREDIENT`, 9,287 `NAMES_BRAND`, 8,101 `OPERATED_BY`, 5,382 `AT_PLANT`, 2,995 `OWNED_BY`, 2,788 `RECALLS`, 1,443 `IS_A`, 1,251 `PART_OF`, 211 `EVIDENCE`, 78 `LIKELY_PRODUCT`, 14 `IS_ADDITIVE` |
| Groups | 7,266 companies, 602 of them at the head of a group; 8,101 plants tied to their operator by the official lists; parent companies (`PART_OF`) and brand owners (`OWNED_BY`): 1,080 and 496 read in the French company register or Wikidata, 171 and 2,499 found by name similarity, kept out of the rings and the headline numbers |
| Ingredients | 1,296 ingredients of the Open Food Facts taxonomy (1,443 `IS_A`, no cycle); 2,768 `CONCERNS_INGREDIENT` read in recall notices and 14,436 in 8,087 alerts that name an ingredient and no product, each from the notice's own text, nothing inferred |
| Recall notices | 11,490 from 24 countries: 8,222 French (RappelConso) and 3,268 from 23 other national authorities (and 1 RASFF notification); 228 notices that lift or close a recall are not counted as recalls ([DATA.md](../DATA.md)) |
| Recall links | 6,320 notices tied to a product or a plant: 5,221 to a plant by the health mark printed in the notice or on its pack photo, 2,287 to a product by barcode; 5,215 have at least one sister product. 5,152 notices only name a brand family, 18 only a likely product |
| Official plant names | 9,468 plants carry their official name or town from the national lists of approved establishments; 561 of them by town only, because the operator is a person |
| Product data | 49% of products have allergen data, 63% an ingredient list; 157,668 links to 407 additives (286 with no known risk, 65 limited, 43 moderate, 13 high); 99,834 products get our score |

## What was checked

Re-run on 18 December 2026 on the store above, with the commands given.

- **The story, three ways.** Recall 17265 names plant `FR-25-155-001`; the plant makes 142 other products; 15 of them have a recall of their own, 7 on or before 29 January 2025 and 8 only after. `scripts/verify.py` checks it with Cypher on the committed example and on the full store; `GET /api/recall/17265` gives the same totals live; Relate's MCP server (`read_cypher`) gives the same 142.
- **An independent recount, without Relate.** `scripts/crosscheck.py` rebuilds the sister lists of every French recall from the raw files in plain Python (only the health mark parser is shared with the build) and compares them with the app's Cypher: **4,618 of 4,618 French recalls that name a plant agree**, 289,888 sister products compared. CI runs it on the example store (29 of 29). The notices of other countries are not redistributed here, so they are left out on both sides.
- **Rebuilt from scratch.** In a fresh copy, `python build.py` on the committed extracts gives the French part of the release file exactly (229,127 nodes, 721,798 relationships, the same 8,222 French notices and links), and `verify.py` and `crosscheck.py` give the same results on the rebuilt file. With `SP_LAYERS=groups,ingredients`, the same build adds the two layers and leaves the rest of the graph identical, node by node, property by property and relationship by relationship (41 checks, run on the store of 9 December 2026). On the full store with both layers, `verify.py` passes and `crosscheck.py` gives the same 4,618 of 4,618.
- **199 tests** (`python -m pytest`), on a copy of the committed example store; 5 of them cover the rings (including a notice limited to one plant), the rolled-back "what if" and the new routes when a layer is absent, and one runs the two rings backtest scripts.
- **Backtests on years of notices, one per episode.** Ring 1, same plant: a new episode within 90 days in 14% of cases (177 of 1,224), against 3.5% of similar plants, x4.12 (3.50 to 4.75); x8.31 counting every notice. With barcode links kept only for products that already had their Open Food Facts page before the notice (98% of them, 2,540 of 2,587): still x4.12 (3.50 to 4.75). Ring 2, same ingredient: x2.82 (1.39 to 4.97), mostly one episode (the 2021 ethylene oxide wave); that wave set aside for both groups, x1.70 (1.27 to 2.21) per episode, partly a difference between products (x1.43, 0.96 to 1.81, for other hazards only). Ring 3, same group: x1.05 (0.81 to 1.49), no signal. A separate script recomputes every cell, ring 2 with the wave set aside included: 53 of 53 checks identical with `--off-created`, 52 of 52 without ([outputs](rings/)). For 81 of 94 undeclared-allergen recalls (86.2%), another product of the same plant already listed the allergen (74.4% for plants of the same size, 46.8% at random). [Details](BACKTESTS.md); `python scripts/rings_backtest.py store/sameplant.rl -o rings.json`, `python scripts/verify_rings.py store/sameplant.rl rings.json`, `GET /api/allergens/backtest`.
- **The oval decides.** 76 of 14,249 French food recall notices (2021 to 2026) limit the recall to one plant: 30 by the oval mark, 46 by a code printed after the barcode (rules checked by hand: 28 of 30 oval notices strictly right, 30 of 30 leniently). Of the 33 barcodes of those oval notices found in the graph, 26 have another plant in Open Food Facts. Across RappelConso, 56 barcodes (of 598 recalled at least twice, each notice naming one plant) were recalled by notices naming different French plants.
- **Links measured by hand.** Brand names read in notices: 323 of 330 right (97.9%); oval marks read on pack photos: 44 of 50, and kept only when the plant is in the graph ([EUROPE.md](EUROPE.md)).
- **Fresh data, every morning.** [daily-check.yml](../.github/workflows/daily-check.yml) asks the RappelConso open data API for notices published since the store was built and counts those that carry the health mark of a plant in the graph or a barcode in the graph. On 9 December 2026 at 17:28 UTC: 18 new notices, 11 of them food, 5 with a health mark, and 4 the graph can already link (3 by the plant's health mark, 1 by two of its barcodes). It never fails on a source outage.
- **Read-only, really.** Relate's public MCP refuses `CREATE` ("Only MATCH queries are allowed for read-query") and, in safe mode, any unbounded read; the agent's Cypher guard refuses writes before they run.

## Found in the sources

Two gaps we met in Open Food Facts while building the graph, measured on its CSV export of 8 December 2026 (4,954,788 rows, one pass) and written up to report to the project:

- **Allergens in the CSV export.** The header has `allergens`, `allergens_en`, `traces`, `traces_tags` and `traces_en`, but no `allergens_tags`. Of the 786,172 products whose `allergens_en` is filled, 652,470 (83%) have an empty `allergens` column. Reading `allergens_en` as well took the share of our products with allergen data from 21% to 49%. Check the header: `curl -sL -r 0-3000000 https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz | zcat 2>/dev/null | head -1 | tr '\t' '\n' | grep -n -E '^(allergens|traces)'`
- **Carob seed flour and E410.** 12,605 products list `en:carob-seed-flour` ("farine de graines de caroube", "Johannisbrotkernmehl", "farina di semi di carrube": legal names of E 410 in the EU additive list) and 12,488 of them have no `en:e410` among their additives; 24,642 products have it. In the ingredients taxonomy the flour's parents are `en:carob-bean` and `en:flour`, with no link to `en:e410` (read on 10 December 2026: `https://static.openfoodfacts.org/data/taxonomies/ingredients.json`). In the graph the two are linked, which is how ring 2 reaches these products from a recall that names E410.

## Graph versus web search

**Sealed benchmark on this store (9 and 10 December 2026).** 39 questions and their answers were computed on the store, committed and hashed before any agent saw a question ([SEAL.md](../bench/v10/SEAL.md), commit `e9c08a0`), then each arm answered three times. Claude with the graph API: 38 of 39 in each pass. Claude with web search alone: 26 of 39 in its full pass, about 20 of 31 on the questions asked in all three passes. On lists and counts, 18 of 19 against 8 of 19; on single facts, 20 of 20 against 18 of 20. Results, every reply and an audit of the debatable keys: [bench/v10/RESULTS.md](../bench/v10/RESULTS.md).

**Earlier run, not sealed.** Does an AI answer food questions better with this graph than with web search? Same model, same 25 questions a shopper, a quality team or a journalist would ask, two arms, graded automatically and strictly against the graph ([bench/RESULTS.md](../bench/RESULTS.md), run on 9 December 2026 on an earlier build of the store with French notices only: 160,710 products, 18,959 plants, 5,573 recalls).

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

## Limits

- **Same plant does not mean affected.** A sister product shares the plant, not necessarily the line, the recipe or the batch. It is a list of things to check first, not a list of things to throw away. Always read the lot numbers and dates on each official notice.
- **A plant code can be a repacking or cutting site**, not the original maker.
- **Open Food Facts is contributor data**, a snapshot of 8 December 2026, not the state on each recall date. The "as of" filter applies to recall notices, not to Open Food Facts. About half of the products have allergen data.
- **The backtests are a retrospective reconstruction, not predictions.** They use today's Open Food Facts data (product-to-plant links, plant size, ingredients, allergens) and French notices only; allergens are read from the French notice text by simple patterns. Most plants with a recall get no other one.
- **Our score is ours.** It is built from public sources with a published method; it is not medical advice and not an official score. "None known" means no concern found in the sources we read.
- **Recalls outside France link thinly.** Few authorities print the oval mark, Open Food Facts holds mostly French products, and history is short where agencies rebuilt their sites: most notices of other countries only name a brand family, which says nothing about a product or a plant. Links read on pack photos and brand names read in notices are measured, not perfect (44 of 50, 97.9%). Austria and Luxembourg are left out (re-use terms); some authorities allow only non-commercial re-use ([EUROPE.md](EUROPE.md)).
- **The store is not updated live**: the daily check says how many new French notices a rebuild would link.
