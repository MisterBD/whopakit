# Recalls from across Europe

Since 9 December 2026, the graph holds official food recall notices from 24 European countries, not only the French ones. This page says where they come from, under which terms, what was left out, and how a notice reaches a product or a plant.

## In numbers

| | Notices |
|---|---|
| Read from the authorities (France and 25 other countries, plus the EU's RASFF Window) | 66,967: 19,479 French, 16,767 from other national authorities, 30,721 RASFF notifications |
| In the graph (`Recall` nodes, each `ISSUED_IN` its country) | **11,502**: 8,226 French, 3,276 from 23 other countries (and 1 RASFF notification); 11,500 counted as recalls, 2 lifted |
| Tied to a product (barcode) or a plant (health mark) | **6,320**: 5,627 French, 693 from other countries |
| Naming a brand family only | 5,164 (no product and no plant is said to be concerned) |
| Lifting or closing a recall (no recall of their own) | 235: Italy 216, Slovenia 9, Denmark 5, the Netherlands 2, Norway 2, Finland 1; 18 tied to the recall they end (`status` `lifted` or `closed`), 10 recalls cancelled in place (9 `lifted`, 1 `closed`; in the title, the reason or the measure field of the notice), 207 left out of the graph, none found (`data/recall_status.json`); none in RappelConso, the RASFF Window or the other sources |
| With an English title next to the original one | 2,408 notices (machine translation, `title_en`) |

Counts per country: `GET /api/stats` (`recall_countries`), and `recalls_by_country` in `store/build-meta.json`.

Refreshed on 18 December 2026: notices published up to that day (RASFF up to 17 December). A notice read on 9 December stays in the files when an authority's rolling list has dropped it since. Hungary (Nébih's list gave no recent notice that day) and Cyprus (the gov.cy list was down) keep the notices read on 9 December. Pack photos were not read again: the notices added on 18 December are linked by their own text only.

## How a notice reaches the graph (`Recall.link`)

| Link | Relationship | Meaning | How sure |
|---|---|---|---|
| `barcode` | `(:Recall)-[:RECALLS]->(:Product)` | the notice lists the barcode of a product in the graph: that product is recalled | exact: the barcode as printed (GS1 check digit verified), leading zeros ignored |
| `health_mark` | `(:Recall)-[:AT_PLANT]->(:Plant)` | the notice prints the oval health mark of a plant in the graph: its other products are sister products | exact: only the notice's health mark field is read (never the free text, where company numbers, lot codes and postcodes look like marks), parsed by `normalize_plant_code` in `build.py` (94 cases in `tests/test_normalize.py`) |
| `+photo` (for example `health_mark+photo`) | the same two | the barcode or the mark was read on the pack photo published with the notice: 223 notices | barcodes decoded from the image (zxing-cpp) or read by a vision model, oval marks read by the vision model; a link is kept only when that barcode or plant code exists in the graph; checked by hand: the mark was read right on 44 of 50 photos |
| `brand_name` | `(:Recall)-[:NAMES_BRAND {how, score}]->(:BrandFamily)` | the notice's brand field (or its title) names a brand family; it gives no barcode and no plant | checked by hand on random samples: 323 of 330 right (97.9%: French 90 of 90, other countries 233 of 240), then 88 of 90 on the sources added last; never read as "this product was recalled" |
| `likely_product` | `(:Recall)-[:LIKELY_PRODUCT {score, method}]->(:Product)` | a name match between the notice and an Open Food Facts product (brand, name, size), with a score: 78 edges, 18 notices with only this link | a lead to check, never a recall |

The app, the API and the MCP tools keep these apart: sister products, cascades and backtests use `barcode` and `health_mark` links only; a notice linked by brand name only shows the brand family it names, and no product.

## Sources and terms

The French notices come from RappelConso (Licence Ouverte 2.0). The other notices are public notices of national food safety authorities, each under its own terms; most of them ask for attribution, and a few for non-commercial use. Whopakit is a non-commercial open-data project that links to each official notice; before any commercial re-use, the terms below must be checked again.

| Country | Authority | Terms of re-use (as published) | Read | In the graph | By barcode or mark |
|---|---|---|---|---|---|
| France | DGCCRF and DGAL, RappelConso | Licence Ouverte 2.0 (Etalab) | 19,479 | 8,226 | 5,627 |
| Italy | Ministero della Salute | CC BY 4.0 | 3,387 | 807 | 249 |
| Germany | BVL, lebensmittelwarnung.de | copyright BVL: non-commercial, unchanged, with attribution | 2,148 | 418 | 12 |
| United Kingdom | Food Standards Agency, Food Standards Scotland | Open Government Licence v3.0 | 1,454 | 397 | 0 |
| Belgium | AFSCA / FAVV | non-commercial re-use citing source and date | 1,021 | 315 | 36 |
| Czechia | SVS and SZPI | public information, re-use with attribution | 2,692 | 284 | 182 |
| Ireland | FSAI | re-use of public sector information, with attribution | 582 | 149 | 35 |
| Netherlands | NVWA | CC0 (texts) | 344 | 129 | 4 |
| Poland | GIS | CC BY-SA 4.0 (texts; the images, CC BY-NC-ND, are not reused) | 503 | 103 | 69 |
| Romania | ANSVSA | public information, no open licence stated | 483 | 100 | 19 |
| Croatia | State Inspectorate (DIRH), HAH | public information, re-use with attribution | 630 | 96 | 12 |
| Switzerland | FSVO / BLV, RecallSwiss | admin.ch terms, no explicit open licence | 624 | 94 | 16 |
| Denmark | Fødevarestyrelsen | Danish public sector information (re-use act), no explicit licence | 519 | 83 | 4 |
| Slovenia | UVHVVR | gov.si content, re-use with attribution | 637 | 78 | 15 |
| Spain | AESAN | re-use allowed, citing source and update date | 194 | 67 | 11 |
| Iceland | MAST | official public notices, no explicit licence | 535 | 50 | 7 |
| Norway | Mattilsynet | texts re-used with attribution (source, URL, date) | 202 | 44 | 2 |
| Finland | Ruokavirasto | use with the source named; commercial use needs an agreement | 133 | 16 | 4 |
| Hungary | Nébih | public sector information, re-use with attribution | 109 | 13 | 3 |
| Slovakia | ŠVPS SR | public information, re-use with attribution | 88 | 13 | 11 |
| Bosnia and Herzegovina | Food Safety Agency of BiH | public information, re-use with attribution | 97 | 8 | 0 |
| Malta | Environmental Health Directorate | gov.mt terms of use | 36 | 7 | 0 |
| Greece | EFET | public sector information (Law 4727/2020), no explicit licence | 284 | 3 | 1 |
| North Macedonia | Food and Veterinary Agency | public information, re-use with attribution | 43 | 1 | 1 |
| Cyprus, Lithuania | Ministry of Health, VMVT | official public information, no open licence stated | 22 | 0 | 0 |
| European Union | RASFF Window | CC BY 4.0 (Commission reuse policy, Decision 2011/833/EU) | 30,721 | 1 | 0 |

A notice enters the graph only when it reaches it: by a barcode, a health mark, a pack photo, a brand family it names or a likely product. RASFF never prints brands, lots, barcodes or plant marks in its public view, so it almost never does. Few countries print the oval mark in their notices (Italy, Poland, Ireland, Czechia and Slovakia do), and the graph comes from Open Food Facts, which holds mostly French products: that is why most notices of other countries link by brand name only.

## Left out

- **Austria (AGES)**: all rights reserved, no re-use without written consent.
- **Luxembourg (ALVA, securite-alimentaire.public.lu)**: personal and private use only, no reproduction without written consent.

Their notices, photo links and English titles are left out of the graph and of every file in this repository (`EXCLUDED_SOURCES` in `build.py`, recorded as `recall_sources_excluded` in the build meta).

Not reachable or not usable on 9 December 2026: Portugal (ASAE and DGAV drop connections), Bulgaria (blocked by a firewall), Sweden (no recall list kept by Livsmedelsverket), Latvia (RASFF relays only), Estonia, Serbia, Montenegro, Moldova and Albania (no usable list).

History is short in many countries, because the agencies rebuilt their sites and dropped older notices (for example Ireland from 2022, Denmark from 2021, Norway from 2024, Spain from 2025).

## Files

- `data/recall_details_eu.json`: lot lines, printed health mark, sale area and link type of each European notice in the graph (3,276 notices, 4,625 lot lines), read by the app's barcode index. `data/recall_details.json` stays RappelConso only.
- `data/recall_titles_en.json`: English titles of the notices that are neither in English nor in French (Gemini 3.1 Flash Lite through OpenRouter; the 85 titles added on 18 December 2026 were translated by Claude, Anthropic), made by `scripts/translate_titles.py`.
- Not in this repository: the per-source files of the collectors (one `<cc>-<source>.jsonl` per source, one JSON object per notice: id, country, authority, url, date, language, title, brand, product, barcodes, lots, best-before dates, health marks, reason, hazard, pathogen, allergen, image, distributors, countries sold, licence) and the links read on pack photos (`<cc>-<source>.links.jsonl`). The pack photos themselves were read once and not kept.

`python build.py` reads these files from `data/raw/recalls-eu/` and `data/raw/recalls-links/` when they are there (`SP_RECALLS_EU`, `SP_RECALLS_LINKS` to read other folders). Without them it builds the French notices only, from the committed RappelConso extract, and leaves `data/recall_details_eu.json` as it is. The full graph, European notices included, is the release asset (`./scripts/fetch_store.sh`).
