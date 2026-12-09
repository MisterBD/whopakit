# Numbers and checks

Exact counts, the checks behind every number of the README, the benchmark and the limits. Back to the [README](../README.md).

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

## What was checked

Re-run on 9 December 2026, with the commands given.

- **The story, three ways.** Recall 17265 names plant `FR-25-155-001`; the plant makes 142 other products; 15 of them have a recall of their own, 7 on or before 29 January 2025 and 8 only after. `scripts/verify.py` checks it with Cypher on the committed example and on the full store; `GET /api/recall/17265` gives the same totals live; Relate's MCP server (`read_cypher`) gives the same 142.
- **An independent recount, without Relate.** `scripts/crosscheck.py` rebuilds the sister lists of every French recall from the raw files in plain Python (only the health mark parser is shared with the build) and compares them with the app's Cypher: **4,613 of 4,613 French recalls that name a plant agree**, 289,412 sister products compared. CI runs it on the example store (29 of 29). The notices of other countries are not redistributed here, so they are left out on both sides.
- **Rebuilt from scratch.** In a fresh copy, `python build.py` on the committed extracts gives the French part of the release file exactly (229,111 nodes, 721,761 relationships, the same 8,206 French notices and links), and `verify.py` and `crosscheck.py` give the same results on the rebuilt file.
- **Two backtests on years of notices.** After a first recall at a plant, about 3 in 10 plants get another notice within 90 days, against fewer than 1 in 25 similar plants (x8.3, interval 7.4 to 9.2; x4.2 against plants that also had recalls before). For 80 of 94 undeclared-allergen recalls (85.1%), another product of the same plant already listed the allergen (74.1% for plants of the same size, 46.6% at random). [Details](BACKTESTS.md); `GET /api/recalls/cascade-backtest`, `GET /api/allergens/backtest`.
- **Links measured by hand.** Brand names read in notices: 323 of 330 right (97.9%); oval marks read on pack photos: 44 of 50, and kept only when the plant is in the graph ([EUROPE.md](EUROPE.md)).
- **Fresh data, every morning.** [daily-check.yml](../.github/workflows/daily-check.yml) asks the RappelConso open data API for notices published since the store was built and counts those that carry the health mark of a plant in the graph or a barcode in the graph. On 9 December 2026 at 17:28 UTC: 18 new notices, 11 of them food, 5 with a health mark, and 4 the graph can already link (3 by the plant's health mark, 1 by two of its barcodes). It never fails on a source outage.
- **Read-only, really.** Relate's public MCP refuses `CREATE` ("Only MATCH queries are allowed for read-query") and, in safe mode, any unbounded read; the agent's Cypher guard refuses writes before they run.

## Graph versus web search

Does an AI answer food questions better with this graph than with web search? Same model, same 25 questions a shopper, a quality team or a journalist would ask, two arms, graded automatically and strictly against the graph ([bench/RESULTS.md](../bench/RESULTS.md), run on 9 December 2026 on store v8, before the notices of other European countries were added).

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
- **The backtests are leads, not predictions.** They use today's Open Food Facts data (plant size, allergens) and French notices only; allergens are read from the French notice text by simple patterns. Most plants with a recall get no other one.
- **Our score is ours.** It is built from public sources with a published method; it is not medical advice and not an official score. "None known" means no concern found in the sources we read.
- **Recalls outside France link thinly.** Few authorities print the oval mark, Open Food Facts holds mostly French products, and history is short where agencies rebuilt their sites: most notices of other countries only name a brand family, which says nothing about a product or a plant. Links read on pack photos and brand names read in notices are measured, not perfect (44 of 50, 97.9%). Austria and Luxembourg are left out (re-use terms); some authorities allow only non-commercial re-use ([EUROPE.md](EUROPE.md)).
- **The store is not updated live**: the daily check says how many new French notices a rebuild would link.
