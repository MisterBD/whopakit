# Data sources and licences

| Source | What we use | Licence | Files in this repository |
|---|---|---|---|
| [Open Food Facts](https://world.openfoodfacts.org/) | Product records with an EU health mark or packager code (`emb_codes_tags`), brands, countries, categories, image URLs | Database: [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/); contents: DbCL; images: CC BY-SA | `data/extract/off-plants-extract-v2.tsv.gz` (14 MB), from the export of 8 December 2026: 4,954,788 products scanned, 160,712 kept with a valid plant code (160,710 distinct barcodes) |
| Open Food Facts, same export | Nutri-Score grade and score, NOVA group, Green-Score (environmental score) grade and value, allergens, traces, for the barcodes above | same as above | `data/extract/off-scores.tsv.gz` (1.6 MB), made by `scripts/extract_scores.py` from the full CSV dump |
| Open Food Facts, same export | Additives (`additives_tags`), ingredient analysis (palm oil, vegan, vegetarian), whether an ingredient list exists | same as above | `data/extract/off-additives.tsv.gz` (1.4 MB), made by `scripts/extract_additives.py` from the full CSV dump |
| [Open Food Facts additives taxonomy](https://static.openfoodfacts.org/data/taxonomies/additives.json) | Names of additives in 8 languages, classes, parent entries, EFSA links and acceptable daily intakes as compiled by Open Food Facts | ODbL | `data/additives_ref.json` (only the 411 entries found in our products, with their parents) |
| EFSA opinions, EU law, IARC, ANSES and peer-reviewed studies | Risk level of each additive (none known, limited, moderate, high), with the rule applied and the sources behind it | cited and linked, not copied: titles, years, DOIs or URLs and a one-line finding | `data/additives_risk.json` (rules and levels), `data/additives_sources.json` (32 sources, each opened and checked on 9 December 2026; `verified_via` says how) |
| [RappelConso](https://rappel.conso.gouv.fr/) via [data.economie.gouv.fr](https://data.economie.gouv.fr/explore/dataset/rappelconso-v2-gtin-espaces/) | Official French recall notices: barcode, health mark, reason, risk, dates, link | [Licence Ouverte 2.0 (Etalab)](https://www.etalab.gouv.fr/licence-ouverte-open-licence/) | `data/extract/rappelconso.json.gz`: 19,433 notices, 6,057 with a health mark, published up to 8 December 2026, 15:32 UTC |
| RappelConso, same file | Lot lines, sale period, printed health mark and sale area of each notice in the graph | same as above | `data/recall_details.json` (3 MB, 8,206 notices, 17,617 lot lines), made by `scripts/recall_details.py` |
| Food safety authorities of 25 other European countries and the EU's RASFF Window (list, terms and counts: [docs/EUROPE.md](docs/EUROPE.md)) | Official recall notices: country, authority, date, title, brand, barcodes, health marks, lots, reason, hazard, link to the notice | each authority's own terms (CC BY 4.0, Open Government Licence, CC0, re-use with attribution, some non-commercial); Austria and Luxembourg left out | not committed (one `<cc>-<source>.jsonl` per source, read from `data/raw/recalls-eu/` when present); in the release store; `data/recall_details_eu.json` (1 MB, 3,318 notices, 4,645 lot lines, written by `build.py`) for the app's barcode index |
| Same notices, machine translation | English titles of the notices that are neither in English nor in French (Gemini 3.1 Flash Lite through OpenRouter) | translations of the titles above | `data/recall_titles_en.json` (13,585 titles), made by `scripts/translate_titles.py` |
| French Ministry of Agriculture (DGAL), [official lists of approved establishments](https://fichiers-publics.agriculture.gouv.fr/dgal/ListesOfficielles/) | Official name and town of French approved plants | public sector information, reused with attribution | `data/plants_fr.json` (3,182 plants matched), fetched 9 December 2026 |
| European Commission [TRACES directory of approved establishments](https://webgate.ec.europa.eu/tracesnt/directory/listing/establishment/publication/index) (lists kept by each national authority), and national lists for Austria (VIS), Portugal (DGAV), Spain (AESAN RGSEAA) and the United Kingdom (FSA, Open Government Licence) | Official name and town of approved plants in 26 other countries | Commission reuse policy (Decision 2011/833/EU, CC BY 4.0 unless stated otherwise); national terms as listed in the file | `data/plants_eu.json` (6,345 plants matched), fetched 9 December 2026; the `meta.sources` block lists every list, URL, format and matching rule |
| Open Food Facts ingredients taxonomy and the products' parsed ingredient lists, same export | Ingredients (1,296 `Ingredient` nodes), their taxonomy parents (`IS_A`) and the declared ingredients of each product (`HAS_INGREDIENT`); the ingredients a recall notice or an alert names are read in its own text (`CONCERNS_INGREDIENT`) | ODbL | not committed; in the release store (`layer_ingredients.py`, `SP_LAYERS=ingredients`) |
| [Wikidata](https://www.wikidata.org/), the French company register ([recherche-entreprises.api.gouv.fr](https://recherche-entreprises.api.gouv.fr/), Sirene data), the Open Food Facts owner field and the operators named in the official lists above | Companies (7,266 `Company` nodes, legal entities only, no person), who operates a plant (`OPERATED_BY`), owns a brand family (`OWNED_BY`), parent companies (`PART_OF`) | CC0; Licence Ouverte 2.0; ODbL | not committed; in the release store (`layer_groups.py`, `SP_LAYERS=groups`) |

## In the graph

The release store (v10, built on 9 December 2026) holds 160,710 products, 18,959 plants (14,508 EU approved plants and 4,451 French packager codes), 20,551 brands in 20,118 brand families, 129 countries, 11,524 recall notices from 24 countries (8,206 French, 3,318 from other national authorities; 6,351 of them tied to a product or a plant, 5,155 naming a brand family only), 407 additives and 32 sources, plus the group and ingredient layers: 7,266 companies, 1,296 ingredients and 8,067 ingredient alerts (notices that name an ingredient and nothing else of the graph). That is 249,059 nodes and 1,011,124 relationships. Without the two layers, the same build gives the previous store (v9, release v1.1.0-hackathon: 232,430 nodes, 729,029 relationships) node for node. It is published as a release asset of v1.2.0-hackathon (`whopakit.rl.gz`, 45 MB, sha256 `25589cc0f8fdc004bac5e06c376df9098e00170fa4752c9f5b24d5ff3e91db6c`; unpacked, 128 MB: `14b23fed2d2c081be6ce3483836b52eff2d6a0be5938fa52993ca7de531bd009`), fetched and checked by `scripts/fetch_store.sh`.

`python build.py` turns the committed files into its French part (`store/sameplant.rl`, 2 min 14 s and 1.6 GB of memory in a fresh copy): the same products, plants, brands and additives, the 8,206 French notices and their links, 128 countries; 229,111 nodes and 721,761 relationships. With the European recall files in `data/raw/recalls-eu/` and the photo links in `data/raw/recalls-links/`, it builds the release store ([docs/EUROPE.md](docs/EUROPE.md)).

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

`examples/morbier.rl` (496 KB) is a small store cut from the full one by `scripts/make_example.py`: plant `FR-25-155-001`, its 142 products, their brands, brand families and countries, the 35 recalls linked to them (29 French, 6 from Switzerland, Spain, Iceland, Italy, Norway and Slovenia) with the countries that issued them and the brand families they name, their 2 additives and 3 sources, with the same constraints and indexes as the full store.

## How plant codes are read

The oval EU health mark (country, approval number, EC suffix such as CE, EC, EG) becomes `COUNTRY-NUMBER` (for example `FR 25.155.001 CE` gives `FR-25-155-001`); French packager codes (`EMB 29039A`) are kept separately. FSC, MSC, organic certifier codes and free text are discarded. Since store v9 the parser also reads the marks of every other European country as they are printed on packs and in notices: several marks in one string, the EC suffix optional (UK marks after Brexit, Swiss marks), glued prints (`PL22050601UE`), GB and UK, EL and GR, Greek and Cyrillic letters, Spanish and Polish numbers printed without their country; a mark of another country printed with or without inner dashes names the same plant, because Open Food Facts holds both spellings. The parser is `normalize_plant_code` in `build.py`; `tests/test_normalize.py` (94 cases) and `tests/test_helpers.py` show examples. For a notice, only its health mark field is read as a plant code, never its free text.

Allergens are the 14 that EU law requires on labels (Regulation 1169/2011, Annex II), as Open Food Facts tags them: milk, gluten, eggs, soybeans, fish, nuts, peanuts, mustard, sulphites, celery, crustaceans, molluscs, sesame and lupin. For a recall, they are read from the French text of the notice (reason and title) by simple patterns in `app.py`.

## Plant names and privacy

An approved establishment can be a farm run by one person. The official lists publish those names; this project does not repeat them. A name is shown only when it carries a company legal form, a clear company word, or the operator holds 3 or more approvals, and never when it carries a first name or a sole-trader sign; for France, the business register (legal form) decides. Otherwise only the town is kept. In this repository, the SIRET number of those hidden French operators is removed as well. Partnerships whose registered name contains a first name are shown by town only.

## Rebuilding the side files

- `scripts/extract_scores.py` and `scripts/extract_additives.py` need the full Open Food Facts CSV dump (about 1.6 GB gzipped, not in this repository): download `https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz` to `data/raw/off-products.csv.gz`, then run each script. `build.py` merges their outputs when they are present and skips them otherwise.
- `scripts/recall_details.py data/extract/rappelconso.json.gz store/sameplant.rl` rewrites `data/recall_details.json` from the committed RappelConso extract. `data/recall_details_eu.json` is written by `build.py` when the European recall files are present.
- `scripts/translate_titles.py` (needs `OPENROUTER_API_KEY` and the European recall files) translates the new titles into `data/recall_titles_en.json`, with a cost cap; `--dry` counts what is left.
- `scripts/make_wasm_graph.py --scope full` (on a copy of the store) then `node scripts/make_wasm_image.mjs static/play/data/whopakit-full.json.gz static/play/data/full` rewrite the store image the in-browser playground opens (`static/play/data/full/`, 12 MB gzipped, committed); `--scope quick` and `static/play/data/quick` give the 45-plant slice the page offers on phones and slow connections, and its export `static/play/data/whopakit-quick.json.gz` is loaded in memory when the browser has no private file system.
- `scripts/make_example.py store/sameplant.rl examples/morbier.rl` rewrites the example store (remove the old one first).
- `scripts/daily_check.py` compares the live RappelConso feed with the committed extracts (notices published since the cut-off, and how many carry a health mark or a barcode in the graph). It runs every day in GitHub Actions.

## Licence of the derived data

The derived database (`data/extract/*.gz`, `data/*.json`, `examples/morbier.rl` and the Relate store built from them) is made available under the ODbL. Contains information from Open Food Facts, available under the ODbL, from RappelConso, available under the Licence Ouverte 2.0, and from the official lists of approved establishments named above. The recall notices of the other European authorities (in the release store, `data/recall_details_eu.json` and `data/recall_titles_en.json`) keep their own terms, listed in [docs/EUROPE.md](docs/EUROPE.md); some allow non-commercial re-use only.

Limits: Open Food Facts is contributor data, as of December 2026, not as of each recall date. Same plant does not mean affected.
