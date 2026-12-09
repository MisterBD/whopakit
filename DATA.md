# Data sources and licences

| Source | What we use | Licence | Files in this repository |
|---|---|---|---|
| [Open Food Facts](https://world.openfoodfacts.org/) | Product records with an EU health mark or packager code (`emb_codes_tags`), brands, countries, categories, image URLs | Database: [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/); contents: DbCL; images: CC BY-SA | `data/extract/off-plants-extract-v2.tsv.gz`, from the export of 8 December 2026: 4,954,788 products scanned, 160,712 kept with a valid plant code (160,710 distinct barcodes) |
| Open Food Facts, same export | Nutri-Score grade and score, NOVA group, Green-Score (environmental score) grade and value, allergens, traces, number of additives, for the barcodes above | same as above | `data/extract/off-scores.tsv.gz` (1.6 MB), made by `scripts/extract_scores.py` from the full CSV dump |
| [RappelConso](https://rappel.conso.gouv.fr/) via [data.economie.gouv.fr](https://data.economie.gouv.fr/explore/dataset/rappelconso-v2-gtin-espaces/) | Official French recall notices: barcode, health mark, reason, risk, dates, link | [Licence Ouverte 2.0 (Etalab)](https://www.etalab.gouv.fr/licence-ouverte-open-licence/) | `data/extract/rappelconso.json.gz`: 19,433 notices, 6,057 with a health mark |
| RappelConso, same file | Lot lines, sale period, printed health mark and sale area of each notice linked in the graph | same as above | `data/recall_details.json` (2 MB, 5,573 notices, 12,014 lot lines), made by `scripts/recall_details.py` |

## In the graph

`python build.py` turns these files into one Relate store (`store/sameplant.rl`, about 98 MB): 160,710 products, 18,959 plants (14,508 EU approved plants and 4,451 French packager codes), 20,551 brands in 20,118 brand families, 128 countries and 5,573 recalls linked to a product or a plant. That is 226,039 nodes and 549,186 relationships.

Coverage of the product properties, over the 160,710 products:

| Property | Products | Share |
|---|---|---|
| Nutri-Score grade (a to e) | 121,784 | 76% |
| NOVA group (1 to 4) | 95,861 | 60% |
| Green-Score grade (a+ to f) | 101,771 | 63% |
| Allergen or trace data (EU 14) | 33,799 | 21% |

`examples/morbier.rl` (300 KB) is a small store cut from the full one by `scripts/make_example.py`: plant `FR-25-155-001`, its 142 products, their brands and countries, and the 29 recalls linked to them.

## How plant codes are read

The oval EU health mark (country, approval number, EC suffix such as CE, EC, EG) becomes `COUNTRY-NUMBER` (for example `FR 25.155.001 CE` gives `FR-25-155-001`); French packager codes (`EMB 29039A`) are kept separately. FSC, MSC, organic certifier codes and free text are discarded.

Allergens are the 14 that EU law requires on labels (Regulation 1169/2011, Annex II), as Open Food Facts tags them: milk, gluten, eggs, soybeans, fish, nuts, peanuts, mustard, sulphites, celery, crustaceans, molluscs, sesame and lupin. For a recall, they are read from the French text of the notice (reason and title) by simple patterns in `app.py`.

## Rebuilding the side files

- `scripts/extract_scores.py` needs the full Open Food Facts CSV dump (about 1.6 GB gzipped, not in this repository): download `https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz` to `data/raw/off-products.csv.gz`, then run `python scripts/extract_scores.py`. `build.py` merges the file when it is present and skips it otherwise.
- `scripts/recall_details.py data/extract/rappelconso.json.gz store/sameplant.rl` rewrites `data/recall_details.json` from the committed RappelConso extract (the output is byte for byte the committed file).
- `scripts/make_example.py store/sameplant.rl examples/morbier.rl` rewrites the example store (remove the old one first).

## Licence of the derived data

The derived database (`data/extract/*.tsv.gz`, `data/recall_details.json`, `examples/morbier.rl` and the Relate store built from them) is made available under the ODbL. Contains information from Open Food Facts, available under the ODbL, and from RappelConso, available under the Licence Ouverte 2.0.

Limits: Open Food Facts is contributor data, as of December 2026, not as of each recall date. Same plant does not mean affected.
