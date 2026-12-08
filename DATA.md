# Data sources and licences

| Source | What we use | Licence | Extract |
|---|---|---|---|
| [Open Food Facts](https://world.openfoodfacts.org/) | Product records with an EU health mark or packager code (`emb_codes_tags`), brands, countries, categories, image URLs | Database: [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/); contents: DbCL; images: CC BY-SA | `data/extract/off-plants-extract-v2.tsv.gz`, from the export of 8 December 2026: 4,954,788 products scanned, 160,712 kept with a valid plant code |
| [RappelConso](https://rappel.conso.gouv.fr/) via [data.economie.gouv.fr](https://data.economie.gouv.fr/explore/dataset/rappelconso-v2-gtin-espaces/) | Official French recall notices: barcode, health mark, reason, dates, link | [Licence Ouverte 2.0 (Etalab)](https://www.etalab.gouv.fr/licence-ouverte-open-licence/) | `data/extract/rappelconso.json.gz`: 19,433 notices, 6,057 with a health mark |

Plant code normalisation: the oval EU health mark (country, approval number, EC suffix such as CE, EC, EG) becomes `COUNTRY-NUMBER` (for example `FR 25.155.001 CE` gives `FR-25-155-001`); French packager codes (`EMB 29039A`) are kept separately. FSC, MSC, organic certifier codes and free text are discarded.

The derived database (`data/extract/off-plants-extract-v2.tsv.gz` and the Relate store built from it) is made available under the ODbL. Contains information from Open Food Facts, available under the ODbL.

Limits: Open Food Facts is contributor data, as of December 2026, not as of each recall date. Same plant does not mean affected.
