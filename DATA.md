# Data sources and licences

| Source | What we use | Licence | Files in this repository |
|---|---|---|---|
| [Open Food Facts](https://world.openfoodfacts.org/) | Product records with an EU health mark or packager code (`emb_codes_tags`), brands, countries, categories, image URLs | Database: [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/); contents: DbCL; images: CC BY-SA | `data/extract/off-plants-extract-v2.tsv.gz` (14 MB), from the export of 8 December 2026: 4,954,788 products scanned, 160,712 kept with a valid plant code (160,710 distinct barcodes) |
| Open Food Facts, same export | Nutri-Score grade and score, NOVA group, Green-Score (environmental score) grade and value, allergens, traces, for the barcodes above | same as above | `data/extract/off-scores.tsv.gz` (1.6 MB), made by `scripts/extract_scores.py` from the full CSV dump |
| Open Food Facts, same export | Additives (`additives_tags`), ingredient analysis (palm oil, vegan, vegetarian), whether an ingredient list exists | same as above | `data/extract/off-additives.tsv.gz` (1.4 MB), made by `scripts/extract_additives.py` from the full CSV dump |
| [Open Food Facts additives taxonomy](https://static.openfoodfacts.org/data/taxonomies/additives.json) | Names of additives in 8 languages, classes, parent entries, EFSA links and acceptable daily intakes as compiled by Open Food Facts | ODbL | `data/additives_ref.json` (only the 411 entries found in our products, with their parents) |
| EFSA opinions, EU law, IARC, ANSES and peer-reviewed studies | Risk level of each additive (none known, limited, moderate, high), with the rule applied and the sources behind it | cited and linked, not copied: titles, years, DOIs or URLs and a one-line finding | `data/additives_risk.json` (rules and levels), `data/additives_sources.json` (32 sources, each opened and checked on 9 December 2026; `verified_via` says how) |
| [RappelConso](https://rappel.conso.gouv.fr/) via [data.economie.gouv.fr](https://data.economie.gouv.fr/explore/dataset/rappelconso-v2-gtin-espaces/) | Official French recall notices: barcode, health mark, reason, risk, dates, link | [Licence Ouverte 2.0 (Etalab)](https://www.etalab.gouv.fr/licence-ouverte-open-licence/) | `data/extract/rappelconso.json.gz`: 19,433 notices, 6,057 with a health mark, published up to 8 December 2026, 15:32 UTC |
| RappelConso, same file | Lot lines, sale period, printed health mark and sale area of each notice linked in the graph | same as above | `data/recall_details.json` (2 MB, 5,573 notices, 12,014 lot lines), made by `scripts/recall_details.py` |
| French Ministry of Agriculture (DGAL), [official lists of approved establishments](https://fichiers-publics.agriculture.gouv.fr/dgal/ListesOfficielles/) | Official name and town of French approved plants | public sector information, reused with attribution | `data/plants_fr.json` (3,182 plants matched), fetched 9 December 2026 |
| European Commission [TRACES directory of approved establishments](https://webgate.ec.europa.eu/tracesnt/directory/listing/establishment/publication/index) (lists kept by each national authority), and national lists for Austria (VIS), Portugal (DGAV), Spain (AESAN RGSEAA) and the United Kingdom (FSA, Open Government Licence) | Official name and town of approved plants in 26 other countries | Commission reuse policy (Decision 2011/833/EU, CC BY 4.0 unless stated otherwise); national terms as listed in the file | `data/plants_eu.json` (6,345 plants matched), fetched 9 December 2026; the `meta.sources` block lists every list, URL, format and matching rule |

## In the graph

`python build.py` turns these files into one Relate store (`store/sameplant.rl`, about 2.5 minutes and 1.6 GB of memory): 160,710 products, 18,959 plants (14,508 EU approved plants and 4,451 French packager codes), 20,551 brands in 20,118 brand families, 128 countries, 5,573 recalls linked to a product or a plant, 407 additives and 32 sources. That is 226,478 nodes and 707,065 relationships. The same file is published as a release asset (`whopakit.rl.gz`, 36 MB, sha256 `044301aca934aa69d9db9702d4a8d3d6da4b222bc4e189e614617303266d0352`; unpacked: `549dfbd9fe7dc432edd2a17dc704094c261842f89667815ec0293bd85d8004f1`), fetched and checked by `scripts/fetch_store.sh`.

Coverage of the product properties, over the 160,710 products:

| Property | Products | Share |
|---|---|---|
| Nutri-Score grade (a to e) | 121,784 | 76% |
| NOVA group (1 to 4) | 95,861 | 60% |
| Green-Score grade (a+ to f) | 101,771 | 63% |
| Allergen or trace data (EU 14) | 78,305 | 49% |
| Ingredient list (additives known) | 101,821 | 63% |
| Our score (at least 2 of its 3 parts known) | 99,834 | 62% |

Plants: 9,468 carry their official name or town (8,907 with a name, 561 by town only).

`examples/morbier.rl` (446 KB) is a small store cut from the full one by `scripts/make_example.py`: plant `FR-25-155-001`, its 142 products, their brands, brand families and countries, the 29 recalls linked to them, their 2 additives and 3 sources, with the same constraints and indexes as the full store.

## How plant codes are read

The oval EU health mark (country, approval number, EC suffix such as CE, EC, EG) becomes `COUNTRY-NUMBER` (for example `FR 25.155.001 CE` gives `FR-25-155-001`); French packager codes (`EMB 29039A`) are kept separately. FSC, MSC, organic certifier codes and free text are discarded. The parser is `normalize_plant_code` in `build.py`; `tests/test_helpers.py` shows examples.

Allergens are the 14 that EU law requires on labels (Regulation 1169/2011, Annex II), as Open Food Facts tags them: milk, gluten, eggs, soybeans, fish, nuts, peanuts, mustard, sulphites, celery, crustaceans, molluscs, sesame and lupin. For a recall, they are read from the French text of the notice (reason and title) by simple patterns in `app.py`.

## Plant names and privacy

An approved establishment can be a farm run by one person. The official lists publish those names; this project does not repeat them. A name is shown only when it carries a company legal form, a clear company word, or the operator holds 3 or more approvals, and never when it carries a first name or a sole-trader sign; for France, the business register (legal form) decides. Otherwise only the town is kept. In this repository, the SIRET number of those hidden French operators is removed as well. Partnerships whose registered name contains a first name are shown by town only.

## Rebuilding the side files

- `scripts/extract_scores.py` and `scripts/extract_additives.py` need the full Open Food Facts CSV dump (about 1.6 GB gzipped, not in this repository): download `https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz` to `data/raw/off-products.csv.gz`, then run each script. `build.py` merges their outputs when they are present and skips them otherwise.
- `scripts/recall_details.py data/extract/rappelconso.json.gz store/sameplant.rl` rewrites `data/recall_details.json` from the committed RappelConso extract.
- `scripts/make_example.py store/sameplant.rl examples/morbier.rl` rewrites the example store (remove the old one first).
- `scripts/daily_check.py` compares the live RappelConso feed with the committed extracts (notices published since the cut-off, and how many carry a health mark or a barcode in the graph). It runs every day in GitHub Actions.

## Licence of the derived data

The derived database (`data/extract/*.gz`, `data/*.json`, `examples/morbier.rl` and the Relate store built from them) is made available under the ODbL. Contains information from Open Food Facts, available under the ODbL, from RappelConso, available under the Licence Ouverte 2.0, and from the official lists of approved establishments named above.

Limits: Open Food Facts is contributor data, as of December 2026, not as of each recall date. Same plant does not mean affected.
